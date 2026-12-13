"""Retrospective weekly decomposition of a single immutable daily calendar."""
from itertools import groupby
from math import ulp
from statistics import median

from statsmodels.tsa.seasonal import STL

from app.analytics.explorer import read_calendar

VERSION = "weekly-stl-mad-v1"
PERIOD = 7
MIN_RUN = 42
SCORE_LIMIT = 3.5
MIN_VIEWS = 5
RELATIVE_FLOOR = 0.10
MAD_SCALE = 0.6744897501960817
STL_SETTINGS = dict(period=PERIOD, robust=True, seasonal=13, trend=15, low_pass=9)
FIT_SETTINGS = dict(inner_iter=2, outer_iter=15)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def weekly_components(values):
    level = median(values)
    # Center the input to limit floating-point loss on large or constant levels.
    fit = STL([v - level for v in values], **STL_SETTINGS).fit(**FIT_SETTINGS)
    return fit.trend + level, fit.seasonal


def fit_run(rows):
    values = [row["actual"] for row in rows]
    level = median(values)
    trends, seasons = weekly_components(values)
    for row, trend, seasonal in zip(rows, trends, seasons, strict=True):
        trend = float(trend)
        seasonal = float(seasonal)
        expected = trend + seasonal
        row.update(trend=trend, seasonal=seasonal, expected=expected, residual=row["actual"] - expected)

    center = median(row["residual"] for row in rows)
    mad = median(abs(row["residual"] - center) for row in rows)
    negligible = max(1e-8, 64 * ulp(float(level)))
    for row in rows:
        difference = row["residual"]
        centered = difference - center
        if mad > negligible:
            score = MAD_SCALE * centered / mad
            row["robust_score"] = score
            flagged = abs(score) >= SCORE_LIMIT and abs(difference) >= MIN_VIEWS and centered * difference > 0
            rule = "robust_mad"
        else:
            floor = max(MIN_VIEWS, RELATIVE_FLOOR * abs(row["expected"]))
            flagged = abs(centered) >= floor and abs(difference) >= floor and centered * difference > 0
            rule = "absolute_relative_fallback"
        if flagged:
            row.update(direction="spike" if difference > 0 else "drop", detection_rule=rule)
    return {"start": rows[0]["date"], "end": rows[-1]["date"], "days": len(rows),
            "median_residual": center, "mad": mad, "mad_tolerance": negligible,
            "scoring_rule": "robust_mad" if mad > negligible else "absolute_relative_fallback"}


def group_events(rows):
    events = []
    for direction, members in groupby(rows, key=lambda row: row["direction"]):
        if direction is None:
            continue
        days = list(members)
        peak = max(days, key=lambda row: abs(row["residual"]))
        expected = peak["expected"]
        events.append({
            "start": days[0]["date"], "end": days[-1]["date"], "duration": len(days),
            "direction": direction, "representative_date": peak["date"], "actual": peak["actual"],
            "expected": expected, "difference": peak["residual"], "detection_rule": peak["detection_rule"],
            "percentage_difference": 100 * peak["residual"] / expected if expected > 0 else None,
        })
    return events


def analyze_anomalies(payload: dict) -> dict:
    start, _, values = read_calendar(payload)
    weekdays = [[] for _ in WEEKDAYS]
    days = []
    for i, (v, observation) in enumerate(zip(values, payload["observations"], strict=True)):
        if v is not None:
            weekdays[(start.weekday() + i) % PERIOD].append(v)
        days.append({"date": observation["date"], "actual": v, "trend": None, "seasonal": None,
                     "expected": None, "residual": None, "robust_score": None,
                     "direction": None, "detection_rule": None})
    runs = []
    for observed, group in groupby(days, key=lambda row: row["actual"] is not None):
        if observed:
            run = list(group)
            if len(run) >= MIN_RUN:
                runs.append(fit_run(run))
    eligible = sum(run["days"] for run in runs)
    events = group_events(days)
    return {
        "method_version": VERSION, "retrospective": True,
        "settings": {**STL_SETTINGS, **FIT_SETTINGS, "min_run_days": MIN_RUN, "score_threshold": SCORE_LIMIT,
                     "mad_scale": MAD_SCALE, "min_deviation_views": MIN_VIEWS, "fallback_fraction": RELATIVE_FLOOR,
                     "mad_tolerance": "max(1e-8, 64 * ulp(run median views))"},
        "eligible_days": eligible, "observed_days": sum(map(len, weekdays)), "runs": runs,
        "status": "insufficient_history" if not eligible else "events_detected" if events else "no_events",
        "weekday_profile": [{"weekday": label, "count": len(group), "median": median(group) if group else None}
                            for label, group in zip(WEEKDAYS, weekdays)],
        "days": days, "events": events, "quality": payload["quality"], "warnings": payload["warnings"],
    }
