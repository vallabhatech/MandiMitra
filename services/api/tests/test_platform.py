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
        with psycopg.connect(cls.dsn) as db:
            for migration in sorted((ROOT / "supabase/migrations").glob("*.sql")):
                db.execute(migration.read_text())
        ingest(cls.dsn, SOURCE, CSV)
        app.dependency_overrides[identity] = synthetic
        cls.api = TestClient(app, base_url="http://test/api/v1")

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        cls.api.close()
        if hasattr(cls, "pg"):
            cls.pg.cleanup()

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
