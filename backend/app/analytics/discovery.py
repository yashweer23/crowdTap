"""Two independent discovery boards over immutable four-week calendars."""
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from statistics import median

from app.analytics.explorer import AnalyticsError, read_calendar


@dataclass(frozen=True)
class DiscoveryPolicy:
    version: str = "weekday-momentum-v1"
    days: int = 28
    cutoff_delay: int = 2
    min_baseline: int = 100
    min_excess: int = 200
    min_gain: int = 100
    positive_steps: int = 2
    require_last_increase: bool = True


POLICY = DiscoveryPolicy()


def period(cutoff: date):
    return {"start": (cutoff - timedelta(days=POLICY.days-1)).isoformat(), "end": cutoff.isoformat()}


def spike_order(row):
    return -Fraction(row["excess"], row["expected"]), -row["excess"], row["peak_date"]


def measure(payload: dict, cutoff: date):
    start, end, counts = read_calendar(payload)
    if end != cutoff or len(counts) != POLICY.days:
        raise AnalyticsError("discovery_range", "Discovery requires the same 28 UTC dates for every article.")
    spikes = []
    comparable = 0
    for i in range(21, 28):
        views = counts[i]
        history = [counts[i-7], counts[i-14], counts[i-21]]
        if views is None or None in history:
            continue
        comparable += 1
        expected = median(history)
        excess = views - expected
        if expected >= POLICY.min_baseline and excess >= POLICY.min_excess:
            spikes.append({"peak_date": (start+timedelta(days=i)).isoformat(), "observed": views,
                           "expected": expected, "excess": excess, "uplift_pct": 100*excess/expected})

    momentum = None
    if comparable == 7:  # All four observations for each weekday are present.
        weeks = [median(counts[i:i+7]) for i in range(0, 28, 7)]
        changes = [b-a for a, b in zip(weeks, weeks[1:])]
        gain = weeks[-1] - weeks[0]
        if (weeks[0] >= POLICY.min_baseline and gain >= POLICY.min_gain
                and sum(delta > 0 for delta in changes) >= POLICY.positive_steps
                and (not POLICY.require_last_increase or changes[-1] > 0)):
            momentum = {"weekly_medians": weeks, "growth_pct": 100*gain/weeks[0], "gain": gain,
                        "latest_change": changes[-1], "acceleration": changes[-1] - changes[-2]}
    return comparable, min(spikes, key=spike_order, default=None), momentum


def boards(evaluated):
    spikes, momentum = [], []
    for topic in evaluated:
        common = {k: topic[k] for k in ("category", "title", "project", "page_id", "snapshot_id")}
        if topic["spike"]:
            spikes.append({**common, **topic["spike"]})
        if topic["momentum"]:
            momentum.append({**common, **topic["momentum"]})
    # Use exact ratios for ordering. Article identity breaks ties independently of catalogue order.
    spikes.sort(key=lambda r: (*spike_order(r)[:2], r["project"], r["page_id"]))
    momentum.sort(key=lambda r: (-Fraction(r["gain"], r["weekly_medians"][0]), -r["gain"],
                                 r["project"], r["page_id"]))
    return {"spikes": spikes, "momentum": momentum}

