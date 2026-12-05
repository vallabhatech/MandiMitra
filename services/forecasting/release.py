"""Evaluate a single source series and publish only after numeric and operator gates.

The input is an approved *as-of* CSV in evaluate.py format. Market, commodity
and optional variety are database UUIDs. A manifest pins the reviewed file,
target trading date, holdout window, thresholds and domain reviewer.
"""

import argparse
import csv
import hashlib
import io
import json
import os
from datetime import datetime, date, timezone
from pathlib import Path
from statistics import median
import math
import psycopg
from psycopg.types.json import Jsonb
from .evaluate import evaluate


def release(data, manifest, dsn):
    checksum = hashlib.sha256(data).hexdigest()
    if not manifest["approved_by"].strip() or checksum != manifest["sha256"]:
        raise ValueError("Input differs from reviewed dataset")
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    groups = {
        tuple(r[k] for k in ("market", "commodity", "variety", "grade", "unit"))
        for r in rows
    }
    if len(groups) != 1:
        raise ValueError("Release one compatible segment at a time")
    market, crop, variety, grade, unit = groups.pop()
    today = datetime.now(timezone.utc).date()
    target = date.fromisoformat(manifest["confirmed_market_date"])
    h = (target - today).days
    if h not in (1, 3, 7):
        raise ValueError("Unsupported market date")
    cutoff = date.fromisoformat(manifest["holdout_start"])
    if any(date.fromisoformat(r["available_on"]) > today for r in rows):
        raise ValueError("Future publication in release data")
    report = evaluate(rows, cutoff, (h,))
    required_count = int(manifest["minimum_evaluations"])
    minimum_coverage = float(manifest["minimum_coverage"])
    if required_count < 1 or not 0 < minimum_coverage <= 1:
        raise ValueError("Invalid review thresholds")
    for split in ("validation", "holdout"):
        metrics = {r["model"]: r for r in report["metrics"] if r["split"] == split}
        trend = metrics.get("trend", {})
        if (
            trend.get("interval_count", 0) < required_count
            or (trend.get("coverage") or 0) < minimum_coverage
            or any(
                trend["mae"] >= metrics[m]["mae"]
                for m in ("last", "seasonal", "median")
            )
        ):
            raise ValueError("Insufficient evidence for a release")
    ordered = sorted(rows, key=lambda r: r["available_on"])
    actual = {
        date.fromisoformat(r["observed_on"]): float(r["modal_price"]) for r in ordered
    }
    days = sorted(actual)
    if (today - days[-1]).days > int(os.getenv("PRICE_STALE_DAYS", "3")):
        raise ValueError("Source series is stale")
    slopes = [
        (actual[b] - actual[a]) / (b - a).days for a, b in zip(days[-7:-1], days[-6:])
    ]
    estimate = max(0, actual[days[-1]] + median(slopes) * (target - days[-1]).days)
    # Calibrate with untouched, out-of-sample absolute errors from validation.
    validation = next(
        r
        for r in report["metrics"]
        if r["split"] == "validation" and r["model"] == "trend"
    )
    radius = validation["p90_abs_error"]
    version = hashlib.sha256(
        (checksum + json.dumps(manifest, sort_keys=True)).encode()
    ).hexdigest()
    if not math.isfinite(estimate):
        raise ValueError("Invalid estimate")
    with psycopg.connect(dsn) as db:
        db.execute("SET LOCAL search_path=mandi,pg_catalog")
        db.execute(
            "INSERT INTO model_registry(version,name,source_checksum,feature_version,training_start,training_end,metrics,approved_by) VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (
                version,
                "rolling-median-slope",
                checksum,
                "asof-v1",
                days[0],
                days[-1],
                Jsonb(report),
                manifest["approved_by"],
            ),
        )
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (version,))
        db.execute(
            """INSERT INTO forecasts(market_id,commodity_id,variety_id,grade,source,price_unit,currency,model_version,data_through_date,target_date,horizon_days,estimate,lower_bound,upper_bound,explanation)
        SELECT %s,%s,%s,%s,%s,%s,'INR',%s,%s,%s,%s,%s,%s,%s,%s WHERE NOT EXISTS(SELECT FROM forecasts WHERE model_version=%s AND target_date=%s)""",
            (
                market,
                crop,
                variety or None,
                grade or None,
                manifest["source"],
                unit,
                version,
                days[-1],
                target,
                h,
                round(estimate, 2),
                round(max(0, estimate - radius), 2),
                round(estimate + radius, 2),
                "Estimate uses the last observed modal price and median daily change across the latest seven observations.",
                version,
                target,
            ),
        )
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        release(
            args.csv.read_bytes(),
            json.loads(args.manifest.read_text()),
            os.environ["MODEL_DATABASE_URL"],
        )
    )
