import csv
import hashlib
import io
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from services.forecasting.release import release


class ReleaseGate(unittest.TestCase):
    def test_baseline_tie_cannot_publish(self):
        today = datetime.now(timezone.utc).date()
        fp = io.StringIO()
        w = csv.writer(fp)
        w.writerow(
            (
                "market",
                "commodity",
                "variety",
                "grade",
                "unit",
                "observed_on",
                "available_on",
                "modal_price",
            )
        )
        for i in range(80):
            day = today - timedelta(days=80 - i)
            w.writerow(("market", "crop", "variety", "grade", "kg", day, day, 8))
        data = fp.getvalue().encode()
        policy = {
            "approved_by": "synthetic test",
            "sha256": hashlib.sha256(data).hexdigest(),
            "holdout_start": str(today - timedelta(days=20)),
            "confirmed_market_date": str(today + timedelta(days=1)),
            "minimum_evaluations": 4,
            "minimum_coverage": 0.80,
        }
        with (
            patch("psycopg.connect") as connect,
            self.assertRaisesRegex(ValueError, "Insufficient evidence"),
        ):
            release(data, policy, "unused")
        connect.assert_not_called()
