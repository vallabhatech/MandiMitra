"""Import a permitted OGD CSV export using an operator-reviewed source manifest."""

import argparse
import csv
import hashlib
import io
import json
import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def reference(db, manifest, row):
    location = "|".join(row[k].strip() for k in ("state", "district", "market"))
    state, district, market = manifest["markets"][location]
    crop = manifest["commodities"][row["commodity"].strip()]
    if not all((state, district, market, crop)):
        raise ValueError("Unmapped reference")

    def uid(*parts):
        return uuid5(NAMESPACE_URL, json.dumps(parts, ensure_ascii=False))

    mid = uid("market", state, district, market)
    cid = uid("commodity", crop)
    db.execute(
        "INSERT INTO markets VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        (mid, market, district, state),
    )
    db.execute(
        "INSERT INTO commodities VALUES(%s,%s) ON CONFLICT DO NOTHING", (cid, crop)
    )
    label = row.get("variety", "").strip()
    vid = None
    if label:
        variety = manifest["varieties"][row["commodity"].strip() + "|" + label]
        vid = uid("variety", str(cid), variety)
        db.execute(
            "INSERT INTO varieties VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (vid, cid, variety),
        )
    return mid, cid, vid


def price(raw):
    if raw is None or not raw.strip():
        return None
    value = Decimal(raw)
    if (
        not value.is_finite()
        or value < 0
        or value > Decimal("1e12")
        or value.as_tuple().exponent < -6
    ):
        raise ValueError("Invalid amount")
    return value


def ingest(dsn, manifest, blob):
    for key in (
        "source",
        "resource",
        "terms",
        "unit",
        "currency",
        "markets",
        "commodities",
        "date_format",
    ):
        if not manifest.get(key):
            raise ValueError("Missing source manifest field: " + key)
    if manifest["unit"] not in ("kg", "quintal") or manifest["currency"] != "INR":
        raise ValueError("Unsupported source denomination")
    checksum = hashlib.sha256(blob).hexdigest()
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as db:
        db.execute("SET search_path=mandi,pg_catalog")
        run = db.execute(
            "INSERT INTO ingestion_runs(source,resource,status,checksum) VALUES(%s,%s,'started',%s) RETURNING id",
            (manifest["source"], manifest["resource"], checksum),
        ).fetchone()["id"]
        manifest_hash = hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest()
        db.execute(
            "UPDATE ingestion_runs SET manifest_checksum=%s,terms_reference=%s,scope=%s WHERE id=%s",
            (manifest_hash, manifest["terms"], Jsonb(manifest.get("filters", {})), run),
        )
        first_date = None
        last_date = None
        counts = dict(
            received=0,
            accepted=0,
            duplicate=0,
            revised=0,
            rejected=0,
            statistical_warnings=0,
        )
        reasons = []
        try:
            rows = csv.DictReader(
                io.StringIO(blob.decode("utf-8-sig"), newline=""), strict=True
            )
            required = {
                "state",
                "district",
                "market",
                "commodity",
                "arrival_date",
                "min_price",
                "max_price",
                "modal_price",
            }
            if not required.issubset(rows.fieldnames or []):
                raise ValueError("Source schema changed")
            for i, row in enumerate(rows, 2):
                counts["received"] += 1
                try:
                    with db.transaction():
                        observed = datetime.strptime(
                            row["arrival_date"], manifest["date_format"]
                        ).date()
                        if observed > datetime.now(timezone.utc).date():
                            raise ValueError("Future observation")
                        values = tuple(
                            price(row[k])
                            for k in ("min_price", "max_price", "modal_price")
                        )
                        lo, hi, modal = values
                        if all(x is None for x in values) or (
                            lo is not None and hi is not None and lo > hi
                        ):
                            raise ValueError("Invalid price range")
                        unit = (row.get("price_unit") or manifest["unit"]).strip()
                        if (
                            unit != manifest["unit"]
                            or (row.get("currency") or "INR") != "INR"
                        ):
                            raise ValueError("Source unit mismatch")
                        refs = reference(db, manifest, row)
                        natural = (
                            *refs,
                            row.get("grade", "").strip() or None,
                            observed,
                            "INR",
                            unit,
                            manifest["source"],
                        )
                        db.execute(
                            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                            (str(natural),),
                        )
                        old = db.execute(
                            "SELECT * FROM observations WHERE (market_id,commodity_id,variety_id,grade,observation_date,currency,price_unit,source) IS NOT DISTINCT FROM (%s,%s,%s,%s,%s,%s,%s,%s)",
                            natural,
                        ).fetchone()
                        quality = (
                            "review"
                            if modal is not None
                            and (
                                (lo is not None and modal < lo)
                                or (hi is not None and modal > hi)
                            )
                            else "observed"
                        )
                        prior = db.execute(
                            """SELECT modal_price FROM observations WHERE market_id=%s AND commodity_id=%s AND variety_id IS NOT DISTINCT FROM %s AND grade IS NOT DISTINCT FROM %s AND observation_date<%s AND currency=%s AND price_unit=%s AND source=%s AND modal_price>0 ORDER BY observation_date DESC LIMIT 1""",
                            natural,
                        ).fetchone()
                        if (
                            prior
                            and modal is not None
                            and "warn_change_fraction" in manifest
                            and abs(modal / prior["modal_price"] - 1)
                            > Decimal(str(manifest["warn_change_fraction"]))
                        ):
                            counts["statistical_warnings"] += 1
                            quality = "review"
                        if not old:
                            db.execute(
                                "INSERT INTO observations(market_id,commodity_id,variety_id,grade,observation_date,currency,price_unit,source,min_price,max_price,modal_price,run_id,retrieved_at,quality,source_line,source_record_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),%s,%s,%s)",
                                (
                                    *natural,
                                    *values,
                                    run,
                                    quality,
                                    i,
                                    row.get("id") or None,
                                ),
                            )
                            outcome = "accepted"
                        elif (
                            tuple(
                                old[k]
                                for k in ("min_price", "max_price", "modal_price")
                            )
                            == values
                        ):
                            outcome = "duplicate"
                        else:
                            db.execute(
                                "INSERT INTO observation_revisions(old_record) SELECT to_jsonb(o) FROM observations o WHERE id=%s",
                                (old["id"],),
                            )
                            db.execute(
                                "UPDATE observations SET min_price=%s,max_price=%s,modal_price=%s,run_id=%s,retrieved_at=now(),quality=%s,source_line=%s,source_record_id=%s WHERE id=%s",
                                (
                                    *values,
                                    run,
                                    quality,
                                    i,
                                    row.get("id") or None,
                                    old["id"],
                                ),
                            )
                            outcome = "revised"
                    first_date = min(first_date, observed) if first_date else observed
                    last_date = max(last_date, observed) if last_date else observed
                    counts[outcome] += 1
                except (KeyError, ValueError, InvalidOperation, AttributeError):
                    counts["rejected"] += 1
                    if len(reasons) < 100:
                        reasons.append(
                            {
                                "line": i,
                                "reason": "Unmapped reference, invalid date, unit or value",
                            }
                        )
            status = "partial" if counts["rejected"] else "succeeded"
        except Exception:
            db.execute(
                "UPDATE ingestion_runs SET finished_at=now(),status='failed',counts=%s,rejections=%s WHERE id=%s",
                (Jsonb(counts), Jsonb(reasons), run),
            )
            raise
        db.execute(
            "UPDATE ingestion_runs SET finished_at=now(),status=%s,counts=%s,rejections=%s,source_start=%s,source_end=%s WHERE id=%s",
            (status, Jsonb(counts), Jsonb(reasons), first_date, last_date, run),
        )
        return {"run_id": str(run), "status": status, **counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            ingest(
                os.environ["INGEST_DATABASE_URL"],
                json.loads(args.manifest.read_text()),
                args.csv.read_bytes(),
            )
        )
    )
