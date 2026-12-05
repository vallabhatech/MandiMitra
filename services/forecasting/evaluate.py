"""Rolling-origin comparison on issue-time-available, date-labelled observations.
Input CSV columns: market,commodity,variety,grade,unit,observed_on,available_on,modal_price.
Corrections can be supplied with a later available_on date.
"""

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, median


def evaluate(rows, holdout_start, horizons=(1, 3, 7)):
    groups = defaultdict(list)
    for row in rows:
        day = date.fromisoformat(row["observed_on"])
        available = date.fromisoformat(row["available_on"])
        value = float(row["modal_price"])
        if available < day or not math.isfinite(value) or value < 0:
            raise ValueError("Invalid dated observation")
        key = tuple(row[k] for k in ("market", "commodity", "variety", "grade", "unit"))
        groups[key].append((available, day, value))
    report = []
    for segment, records in sorted(groups.items()):
        records.sort()
        final = {d: v for _, d, v in records}
        for h in horizons:
            samples = defaultdict(list)
            residuals = defaultdict(list)
            for target, actual in sorted(final.items()):
                origin = target - timedelta(days=h)
                history = {d: v for a, d, v in records if a <= origin and d <= origin}
                days = sorted(history)
                weekday = [d for d in days if d.weekday() == target.weekday()]
                if not weekday or len(days) < 7:
                    continue
                preds = {
                    "last": history[days[-1]],
                    "seasonal": history[weekday[-1]],
                    "median": median(history[d] for d in days[-7:]),
                }
                # Candidate extrapolates a robust historical daily slope.
                slopes = [
                    (history[b] - history[a]) / (b - a).days
                    for a, b in zip(days[-7:-1], days[-6:])
                ]
                preds["trend"] = max(
                    0, preds["last"] + median(slopes) * (target - days[-1]).days
                )
                for model, pred in preds.items():
                    calibration = [
                        abs(history[d] - p)
                        for d, p in residuals[model]
                        if d in history and d < holdout_start
                    ]
                    radius = (
                        sorted(calibration)[
                            min(
                                len(calibration) - 1,
                                math.ceil(0.9 * (len(calibration) + 1)) - 1,
                            )
                        ]
                        if len(calibration) >= 10
                        else None
                    )
                    split = "holdout" if target >= holdout_start else "validation"
                    samples[model, split].append((actual, pred, radius))
                    residuals[model].append((target, pred))
            for (model, split), values in samples.items():
                errors = [abs(y - p) for y, p, _ in values]
                calibrated = [(y, p, r) for y, p, r in values if r is not None]
                scale = sum(abs(y) for y, _, _ in values)
                report.append(
                    dict(
                        segment=segment,
                        horizon=h,
                        model=model,
                        split=split,
                        count=len(values),
                        mae=mean(errors),
                        median_error=median(errors),
                        wape=sum(errors) / scale if scale else None,
                        smape=mean(
                            2 * abs(y - p) / (abs(y) + abs(p)) if y or p else 0
                            for y, p, _ in values
                        ),
                        interval_count=len(calibrated),
                        p90_abs_error=sorted(errors)[math.ceil(0.9 * len(errors)) - 1],
                        pinball_05=mean(
                            max(0.05 * (y - max(0, p - r)), -0.95 * (y - max(0, p - r)))
                            for y, p, r in calibrated
                        )
                        if calibrated
                        else None,
                        pinball_95=mean(
                            max(0.95 * (y - p - r), -0.05 * (y - p - r))
                            for y, p, r in calibrated
                        )
                        if calibrated
                        else None,
                        coverage=mean(abs(y - p) <= r for y, p, r in calibrated)
                        if calibrated
                        else None,
                    )
                )
    return {"approved": False, "holdout_start": str(holdout_start), "metrics": report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--holdout-start", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    with open(args.csv, newline="") as f:
        print(json.dumps(evaluate(csv.DictReader(f), args.holdout_start), indent=2))
