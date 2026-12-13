"""Compare immutable daily-calendar snapshots in input order, without I/O."""
from datetime import timedelta
from fractions import Fraction
from math import sqrt

from app.analytics.explorer import AnalyticsError, growth, read_calendar


VERSION = "comparison-v1"


def ranks(values):
    """Competition ranks, with equal values sharing rank and None ineligible."""
    eligible = sorted((value for value in values if value is not None), reverse=True)
    return [eligible.index(value) + 1 if value is not None else None for value in values]


def paired_correlation(left, right):
    pairs = [(x, y) for x, y in zip(left, right, strict=True) if x is not None and y is not None]
    n = len(pairs)
    value = None
    reason = None
    if n < 3:
        reason = "At least three paired dates are required."
    else:
        xs, ys = zip(*pairs)
        # Exact integer centered sums avoid cancellation for large, close counts.
        xx = n * sum(x*x for x in xs) - sum(xs)**2
        yy = n * sum(y*y for y in ys) - sum(ys)**2
        if xx == 0 or yy == 0:
            reason = "At least one series is constant on the paired dates."
        else:
            xy = n * sum(x*y for x, y in pairs) - sum(xs)*sum(ys)
            value = max(-1., min(1., xy / sqrt(xx*yy)))
    return {"value": value, "paired_days": n, "reason": reason}


def daily_changes(values):
    return [None] + [b-a if a is not None and b is not None else None
                     for a, b in zip(values, values[1:])]


def compare_snapshots(snapshots: list[dict]) -> dict:
    if not 2 <= len(snapshots) <= 5:
        raise AnalyticsError("invalid_comparison", "Choose two to five articles.")
    topics, calendars, identities = [], [], set()
    shared_range = None
    for snapshot in snapshots:
        p = snapshot["payload"]
        start, end, values = read_calendar(p)
        if p.get("content_hash") != snapshot["content_hash"] or p["policy_version"] != snapshot["policy_version"]:
            raise AnalyticsError("invalid_dataset_format", "Snapshot metadata is inconsistent.")
        if shared_range is not None and shared_range != (start, end):
            raise AnalyticsError("incompatible_dates", "All snapshots must have the same requested dates.")
        shared_range = (start, end)
        source = p["source"]
        dimensions = tuple(source.get(k) for k in ("project", "access", "agent", "granularity"))
        if dimensions != ("en.wikipedia", "all-access", "user", "daily"):
            raise AnalyticsError("incompatible_series", "Choose daily English Wikipedia user pageviews with all access methods.")
        identity = (source["project"], source["page_id"])
        if identity in identities:
            raise AnalyticsError("duplicate_article", "Each snapshot must represent a distinct Wikipedia article.")
        identities.add(identity)
        calendars.append(values)  # read_calendar verified each row's actual date against start + offset.
        base = values[:7]
        baseline_error = None
        if len(base) < 7 or None in base:
            baseline_error = "The first seven calendar days must all be observed."
        elif sum(base) == 0:
            baseline_error = "The baseline mean is zero."
        baseline_total = sum(base) if baseline_error is None else None
        topics.append({
            "snapshot_id": snapshot["id"], "content_hash": snapshot["content_hash"], "source": source,
            "quality": p["quality"], "warnings": p["warnings"], "absolute": values,
            "baseline_reason": baseline_error,
            "indexed": [700*v/baseline_total if v is not None and baseline_total else None for v in values],
            "growth": [growth(values, end, w) for w in (7, 30)],
        })

    combined = [sum(day) if None not in day else None for day in zip(*calendars, strict=True)]
    compared = sum(total is not None for total in combined)
    totals = []
    for topic, values in zip(topics, calendars):
        total = sum(v for v, s in zip(values, combined) if s is not None) if compared else None
        totals.append(total)
        topic["total"] = total
        topic["share"] = [100*v/s if s else None for v, s in zip(values, combined)]
    for topic, rank in zip(topics, ranks(totals)):
        topic["total_rank"] = rank
    for i in range(2):
        windows = [topic["growth"][i] for topic in topics]
        rates = [Fraction(w["absolute_change"], w["previous_total"]) if w["previous_total"] else None for w in windows]
        for window, rank in zip(windows, ranks(rates)):
            window["rank"] = rank
    correlations = {}
    for mode, series in (("levels", calendars), ("changes", list(map(daily_changes, calendars)))):
        correlations[mode] = [[paired_correlation(a, b) for b in series] for a in series]
    return {
        "method_version": VERSION, "requested_range": snapshots[0]["payload"]["requested_range"],
        "dates": [r["date"] for r in snapshots[0]["payload"]["observations"]],
        "baseline_range": {"start": start.isoformat(), "end": (start + timedelta(days=6)).isoformat()},
        "compared_days": compared, "total_reason": None if compared else "No dates have observations for every article.",
        "share_reasons": ["Missing article observation." if s is None else "Combined views are zero." if s == 0 else None for s in combined],
        "topics": topics, "correlations": correlations,
    }
