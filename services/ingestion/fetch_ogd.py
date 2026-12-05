"""Retrieve an approved resource through the OGD JSON API and import completed pages."""

import argparse
import csv
import io
import json
import os
import random
import time
from uuid import UUID
from pathlib import Path
import httpx
import psycopg
from psycopg.types.json import Jsonb
from .import_prices import ingest


def fetch(manifest, dsn, key):
    resource = str(UUID(manifest["resource"]))
    url = "https://api.data.gov.in/resource/" + resource
    offset = 0
    total = None
    runs = []
    # Store batch metadata even if the very first request fails.
    with psycopg.connect(dsn, autocommit=True) as db:
        batch = db.execute(
            "INSERT INTO mandi.ingestion_runs(source,resource,status,adapter_version) VALUES(%s,%s,'started','ogd-pages-1') RETURNING id",
            (manifest["source"], resource),
        ).fetchone()[0]
        try:
            with httpx.Client(timeout=30) as client:
                while total is None or offset < total:
                    params = {
                        "api-key": key,
                        "format": "json",
                        "limit": "500",
                        "offset": str(offset),
                    }
                    for field, value in manifest.get("filters", {}).items():
                        if field not in {
                            "state",
                            "district",
                            "market",
                            "commodity",
                            "variety",
                        }:
                            raise ValueError("Unknown source filter")
                        params[f"filters[{field}]"] = value
                    for attempt in range(4):
                        try:
                            response = client.get(url, params=params)
                            if response.status_code not in (429, 500, 502, 503, 504):
                                break
                        except httpx.TransportError:
                            if attempt == 3:
                                raise RuntimeError("Provider unavailable") from None
                        if attempt < 3:
                            time.sleep(2**attempt + random.random())
                    if response.status_code != 200:
                        raise RuntimeError("Provider rejected the request")
                    payload = response.json()
                    reported = int(payload["total"])
                    if total is not None and reported != total:
                        raise ValueError(
                            "Provider result count changed during retrieval"
                        )
                    total = reported
                    rows = payload["records"]
                    if (
                        not isinstance(rows, list)
                        or int(payload.get("offset", offset)) != offset
                        or (not rows and offset < total)
                    ):
                        raise ValueError("Incomplete page")
                    if rows:
                        out = io.StringIO()
                        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
                        writer.writeheader()
                        writer.writerows(rows)
                        runs.append(ingest(dsn, manifest, out.getvalue().encode()))
                        offset += len(rows)
                    if offset > total:
                        raise ValueError("Unexpected page size")
            status = "partial" if any(r["rejected"] for r in runs) else "succeeded"
        except Exception:
            status = "partial" if runs else "failed"
            raise
        finally:
            db.execute(
                "UPDATE mandi.ingestion_runs SET status=%s,finished_at=now(),counts=%s WHERE id=%s",
                (status, Jsonb({"records": offset, "pages": runs}), batch),
            )
    return {"records": offset, "status": status}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            fetch(
                json.loads(args.manifest.read_text()),
                os.environ["INGEST_DATABASE_URL"],
                os.environ["OGD_API_KEY"],
            )
        )
    )
