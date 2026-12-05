"""Apply new migrations in order with checksum verification under a database lock."""

import hashlib
import os
from pathlib import Path
import psycopg


def migrate(dsn):
    root = Path(__file__).resolve().parents[1] / "supabase/migrations"
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute("SELECT pg_advisory_lock(hashtextextended('mandimitra/schema',0))")
        db.execute("CREATE SCHEMA IF NOT EXISTS mandi_operations")
        db.execute(
            "CREATE TABLE IF NOT EXISTS mandi_operations.migrations(name text PRIMARY KEY,sha256 text NOT NULL,applied_at timestamptz DEFAULT now())"
        )
        for path in sorted(root.glob("*.sql")):
            source = path.read_bytes()
            checksum = hashlib.sha256(source).hexdigest()
            current = db.execute(
                "SELECT sha256 FROM mandi_operations.migrations WHERE name=%s",
                (path.name,),
            ).fetchone()
            if current:
                if current[0] != checksum:
                    raise RuntimeError("Applied migration changed: " + path.name)
                continue
            script = source.decode().strip()
            if not script.startswith("BEGIN;") or not script.endswith("COMMIT;"):
                raise ValueError("Migration must have explicit transaction boundaries")
            with db.transaction():
                db.execute(script.removeprefix("BEGIN;").removesuffix("COMMIT;"))
                db.execute(
                    "INSERT INTO mandi_operations.migrations(name,sha256) VALUES(%s,%s)",
                    (path.name, checksum),
                )
            print("Applied", path.name)


if __name__ == "__main__":
    migrate(os.environ["MIGRATION_DATABASE_URL"])
