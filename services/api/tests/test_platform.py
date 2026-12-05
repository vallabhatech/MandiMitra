"""Real PostgreSQL integration with synthetic identities and OGD-shaped test rows."""

import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
from uuid import uuid4, UUID
import psycopg
from fastapi import Header
from fastapi.testclient import TestClient
from services.api.app.main import app
from services.api.app.core import identity, Identity
from services.ingestion.import_prices import ingest
from services.forecasting.evaluate import evaluate

ROOT = Path(__file__).resolve().parents[3]
SOURCE = dict(
    source="synthetic fixture",
    resource="test",
    terms="synthetic",
    unit="quintal",
    currency="INR",
    markets={"S|D|M": ["S", "D", "M"]},
    commodities={"C": "C"},
    varieties={"C|V": "V"},
    date_format="%d/%m/%Y",
)
CSV = b"state,district,market,commodity,variety,grade,arrival_date,min_price,max_price,modal_price\nS,D,M,C,V,G,01/01/2020,10,30,20\n"


def synthetic(x_test_actor: str | None = Header(None)):
    if not x_test_actor:
        return Identity()
    role, uid = x_test_actor.split("/")
    return Identity(UUID(uid), role)


class Platform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        if "MANDI_TEST_DSN" in os.environ:
            cls.dsn = os.environ["MANDI_TEST_DSN"]
        else:
            import pgserver
            import secrets
            import socket

            password = secrets.token_hex(24)
            folder = Path(cls.temp.name)
            pw = folder / "password"
            pw.write_text(password)
            cluster = folder / "data"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            pgserver.initdb(
                ["-U", "suite", "--auth=scram-sha-256", "--pwfile=" + str(pw)],
                pgdata=cluster,
            )
            with (cluster / "postgresql.conf").open("a") as f:
                f.write(
                    f"\nlisten_addresses='127.0.0.1'\nunix_socket_directories=''\nport={port}\n"
                )
            pgserver.pg_ctl(
                ["start", "-w", "-l", str(folder / "postgres.log")], pgdata=cluster
            )
            cls.addClassCleanup(pgserver.pg_ctl, ["stop", "-w"], pgdata=cluster)
            cls.dsn = f"postgresql://suite:{password}@127.0.0.1:{port}/postgres"
        os.environ["DATABASE_URL"] = cls.dsn
        from infra.migrate import migrate

        migrate(cls.dsn)
        migrate(cls.dsn)
        ingest(cls.dsn, SOURCE, CSV)
        app.dependency_overrides[identity] = synthetic
        cls.api = TestClient(app, base_url="http://test/api/v1")

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.api.close()

    def user(self, role):
        return {"x-test-actor": role + "/" + str(uuid4())}

    def check(self, method, path, expected=200, **kwargs):
        r = self.api.request(method, path, **kwargs)
        self.assertEqual(r.status_code, expected, (path, r.text))
        return r.json()

    def test_market(self):
        self.assertEqual(ingest(self.dsn, SOURCE, CSV)["duplicate"], 1)
        self.assertEqual(
            ingest(self.dsn, SOURCE, CSV.replace(b",20\n", b",21\n"))["revised"], 1
        )
        self.assertEqual(
            ingest(self.dsn, SOURCE, CSV.replace(b"S,D,M", b"S,D,X"))["rejected"], 1
        )
        self.assertEqual(
            ingest(self.dsn, SOURCE, CSV.replace(b"10,30", b"50,30"))["rejected"], 1
        )
        self.assertEqual(
            self.check("GET", "markets/nearby?latitude=17&longitude=78"), []
        )
        row = self.check("GET", "prices")["data"][0]
        self.assertEqual((row["freshness"], row["modal_price"]), ("stale", "21"))
        self.assertEqual(self.check("GET", "prices?from=2090-01-01")["data"], [])
        self.check("GET", "prices?from=2025-01-01&to=2024-01-01", 422)

    def test_trade_chat(self):
        farmer = self.user("farmer")
        buyer = self.user("buyer")
        outsider = self.user("buyer")
        crop = self.check("GET", "commodities")[0]["id"]
        data = dict(
            commodity_id=crop,
            quantity="10",
            quantity_unit="kg",
            availability_from="2026-12-05",
            quality_notes="Synthetic",
            public_location_label="D",
        )
        self.check("POST", "listings", 401, json=data)
        self.check("POST", "listings", 403, json=data, headers=buyer)
        lot = self.check("POST", "listings", 201, json=data, headers=farmer)["id"]
        self.check("GET", "listings/" + lot, 404, headers=buyer)
        self.check("POST", f"listings/{lot}/publish", headers=farmer)
        self.assertIn(lot, [r["id"] for r in self.check("GET", "listings")["data"]])
        bid = dict(
            offered_price="50",
            price_unit="kg",
            currency="INR",
            quantity="10",
            quantity_unit="kg",
            terms="Synthetic",
            validity_until=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        )

        def offer(owner):
            return self.check(
                "POST", f"listings/{lot}/bids", 201, json=bid, headers=owner
            )["id"]

        key = {**buyer, "Idempotency-Key": str(uuid4())}
        first = offer(key)
        self.assertEqual(first, offer(key))
        second = offer(outsider)
        comparison = self.check(
            "GET", f"listings/{lot}/offer-comparison", headers=farmer
        )
        self.assertEqual(float(comparison[0]["estimated_net"]), 500)
        chat = self.check("GET", "conversations", headers=buyer)[0]["id"]
        self.check("GET", f"conversations/{chat}/messages", 404, headers=outsider)
        self.check(
            "POST",
            f"conversations/{chat}/messages",
            201,
            json={"body": "synthetic message"},
            headers=buyer,
        )
        self.assertEqual(
            len(self.check("GET", f"conversations/{chat}/messages", headers=farmer)), 1
        )

        def accept(b):
            return self.api.post(f"bids/{b}/accept", headers=farmer).status_code

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(accept, [first, second])), [200, 409])
        self.assertEqual(
            self.check("GET", "listings/" + lot, headers=farmer)["status"], "awarded"
        )
        self.assertEqual(len(self.check("GET", "me/notifications", headers=farmer)), 2)
        report = self.check(
            "POST",
            "reports",
            201,
            headers=farmer,
            json=dict(target_type="bid", target_id=first, category="test"),
        )
        self.check("GET", "admin/reports", 403, headers=buyer)
        self.check(
            "POST",
            f"admin/reports/{report['id']}/resolve",
            headers=self.user("admin"),
            json={"resolution": "Checked synthetic case"},
        )

    def test_onboarding_and_moderation(self):
        user = self.user("member")
        self.check("POST", "me/enroll", 422, headers=user, json={"role": "admin"})
        self.check("POST", "me/enroll", headers=user, json={"role": "farmer"})
        self.assertEqual(self.check("GET", "me", headers=user)["role"], "farmer")
        self.check("POST", "me/enroll", 409, headers=user, json={"role": "buyer"})
        self.check("PUT", "me/language", headers=user, json={"language": "te"})
        self.assertEqual(self.check("GET", "me", headers=user)["language"], "te")
        lot = self.check(
            "POST",
            "listings",
            201,
            headers=user,
            json={
                "commodity_id": self.check("GET", "commodities")[0]["id"],
                "quantity": "1",
                "quantity_unit": "kg",
                "availability_from": "2026-01-01",
                "public_location_label": "Synthetic",
            },
        )["id"]
        self.check("POST", f"listings/{lot}/publish", headers=user)
        admin = self.user("admin")
        self.check(
            "POST",
            f"admin/listings/{lot}/pause",
            headers=admin,
            json={"resolution": "Review"},
        )
        self.check("POST", f"listings/{lot}/publish", 403, headers=user)
        self.check(
            "POST",
            f"admin/listings/{lot}/release",
            headers=admin,
            json={"resolution": "Resolved"},
        )
        self.check("POST", f"listings/{lot}/publish", headers=user)
        self.check("POST", f"listings/{lot}/close", headers=user)

    def test_push_token_ownership(self):
        from cryptography.fernet import Fernet
        from unittest.mock import patch

        owner = self.user("buyer")
        with patch.dict(
            os.environ, DEVICE_ENCRYPTION_KEY=Fernet.generate_key().decode()
        ):
            record = self.check(
                "POST",
                "devices/push-tokens",
                headers=owner,
                json={"token": "synthetic-device-registration", "platform": "android"},
            )
            self.check(
                "DELETE",
                "devices/push-tokens/" + record["id"],
                404,
                headers=self.user("buyer"),
            )
            self.check("DELETE", "devices/push-tokens/" + record["id"], headers=owner)

    def test_forecast_safety(self):
        self.assertIsNone(
            self.check("GET", f"forecasts?market_id={uuid4()}&commodity_id={uuid4()}")[
                "data"
            ]
        )
        start = date(2020, 1, 1)
        rows = [
            dict(
                market="A",
                commodity="C",
                grade="G",
                variety="V",
                unit="kg",
                observed_on=str(start + timedelta(days=i)),
                available_on=str(start + timedelta(days=i + 100)),
                modal_price="20",
            )
            for i in range(50)
        ]
        self.assertEqual(evaluate(rows, start + timedelta(days=35))["metrics"], [])
        for r in rows:
            r["available_on"] = r["observed_on"]
        report = evaluate(rows, start + timedelta(days=35))
        self.assertEqual(
            {r["model"] for r in report["metrics"]},
            {"last", "seasonal", "median", "trend"},
        )
        self.assertTrue(all(r["mae"] == 0 for r in report["metrics"]))

    def test_restore_rehearsal(self):
        """Restore a real backup to a separate database in the isolated suite cluster."""
        import subprocess
        from pgserver._commands import POSTGRES_BIN_PATH
        from psycopg.conninfo import conninfo_to_dict, make_conninfo
        from psycopg import sql

        archive = Path(self.temp.name) / "fixture.dump"
        args = conninfo_to_dict(self.dsn)
        env = {**os.environ, "PGPASSWORD": args.pop("password", "")}
        source = make_conninfo(**args)
        name = "restore_" + uuid4().hex
        with psycopg.connect(self.dsn, autocommit=True) as db:
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        dest = make_conninfo(**dict(args, dbname=name))
        subprocess.run(
            [
                POSTGRES_BIN_PATH / "pg_dump",
                "--format=custom",
                "--file",
                str(archive),
                "--dbname",
                source,
            ],
            env=env,
            check=True,
        )
        subprocess.run(
            [
                POSTGRES_BIN_PATH / "pg_restore",
                "--exit-on-error",
                "--dbname",
                dest,
                str(archive),
            ],
            env=env,
            check=True,
        )
        with psycopg.connect(dest, password=env["PGPASSWORD"]) as db:
            self.assertGreater(
                db.execute("SELECT count(*) FROM mandi.observations").fetchone()[0], 0
            )
            db.execute("SET LOCAL ROLE mandi_request")
            self.assertEqual(
                db.execute("SELECT count(*) FROM mandi.profiles").fetchone()[0], 0
            )

    def test_reference_audit(self):
        crop = self.check("GET", "commodities")[0]
        admin = self.user("admin")
        change = {"name": crop["name"], "reason": "Synthetic governance rehearsal"}
        self.check(
            "PATCH",
            "admin/references/commodities/" + crop["id"],
            403,
            headers=self.user("buyer"),
            json=change,
        )
        self.check(
            "PATCH",
            "admin/references/commodities/" + crop["id"],
            headers=admin,
            json=change,
        )
        self.assertEqual(
            self.check("GET", "admin/audit", headers=admin)[0]["action"],
            "reference.rename",
        )
        self.assertIn("feed_runs", self.check("GET", "admin/operations", headers=admin))

    def test_partial_provider_page(self):
        import httpx
        from unittest.mock import patch
        from services.ingestion.fetch_ogd import fetch

        resource = str(uuid4())
        manifest = dict(SOURCE, resource=resource)
        fields = CSV.decode().strip().splitlines()
        row = dict(zip(fields[0].split(","), fields[1].split(",")))
        original_client = httpx.Client

        def route(req):
            records = [row] if req.url.params["offset"] == "0" else []
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "records": records,
                    "offset": req.url.params["offset"],
                },
            )

        with patch(
            "services.ingestion.fetch_ogd.httpx.Client",
            side_effect=lambda **kwargs: original_client(
                transport=httpx.MockTransport(route), **kwargs
            ),
        ):
            with self.assertRaisesRegex(ValueError, "Incomplete page"):
                fetch(manifest, self.dsn, "fixture-only")
        with psycopg.connect(self.dsn) as db:
            state = db.execute(
                "SELECT status,counts FROM mandi.ingestion_runs WHERE resource=%s AND adapter_version='ogd-pages-1'",
                (resource,),
            ).fetchone()
            self.assertEqual((state[0], state[1]["records"]), ("partial", 1))
