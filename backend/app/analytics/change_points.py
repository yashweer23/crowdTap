"""Retrospective segmented regression on the weekly-adjusted daily calendar."""
from dataclasses import asdict, dataclass
from itertools import groupby

import numpy as np

from app.analytics.anomalies import FIT_SETTINGS, MIN_RUN, STL_SETTINGS, weekly_components
from app.analytics.explorer import read_calendar


@dataclass(frozen=True)
class Policy:
    version: str = "weekly-segmented-v1"
    min_run: int = MIN_RUN
    min_segment: int = 14
    max_breaks_per_run: int = 6
    min_gain_fraction: float = 0.18
    min_effect_views: float = 8.0
    relative_effect: float = 0.05
    penalty_factor: float = 0.25
    ambiguity_gain_ratio: float = 0.90
    ambiguity_radius_days: int = 3


def protected_signal(values):
    """Median of three consecutive adjusted levels; continue the interior line at the edges."""
    middle = np.median(np.lib.stride_tricks.sliding_window_view(values, 3), axis=1)
    return np.r_[2 * middle[0] - middle[1], middle, 2 * middle[-1] - middle[-2]]


def basis(x, day, kind):
    if kind == "level_shift":
        return (x >= day).astype(float)
    return np.maximum(x - day, 0)


def regression(x, y, breaks):
    design = np.column_stack([np.ones_like(x), x] + [basis(x, k, kind) for k, kind in breaks])
    coefficients = np.linalg.lstsq(design, y, rcond=None)[0]
    return design, coefficients, design @ coefficients


def candidates(x, y, breaks, dates, effect, policy):
    """Score adding one term after projecting out terms already in the model."""
    design, _, fitted = regression(x, y, breaks)
    q = np.linalg.qr(design, mode="reduced")[0]
    residual = y - fitted
    loss = residual @ residual
    penalty = max(policy.min_gain_fraction * loss,
                  policy.penalty_factor * policy.min_segment * effect**2)
    for k in dates:
        if any(abs(k - day) < policy.min_segment for day, _ in breaks):
            continue
        for kind in ("level_shift", "trend_change"):
            term = basis(x, k, kind)
            independent = term - q @ (q.T @ term)
            norm = independent @ independent
            if norm <= 0:
                continue
            coefficient = (independent @ residual) / norm
            magnitude = abs(coefficient) * (policy.min_segment if kind == "trend_change" else 1)
            gain = coefficient**2 * norm
            if gain >= penalty and magnitude >= effect:
                yield float(gain), (k, kind)


def fit_segments(adjusted, policy):
    x = np.arange(len(adjusted), dtype=float)
    offset = float(np.median(adjusted))
    y = protected_signal(adjusted - offset)
    effect = max(policy.min_effect_views, policy.relative_effect * abs(offset))
    possible = range(policy.min_segment, len(y) - policy.min_segment + 1)
    breaks = []
    for _ in range(policy.max_breaks_per_run):
        best = max(candidates(x, y, breaks, possible, effect, policy), key=lambda c: c[0], default=None)
        if best is None:
            break
        breaks.append(best[1])
    # Recheck contributions after joint refitting. A later term can supersede an earlier one.
    breaks.sort()
    for term in breaks.copy():
        others = [b for b in breaks if b != term]
        if not any(b == term for _, b in candidates(x, y, others, [term[0]], effect, policy)):
            breaks.remove(term)
    ambiguous = {}
    for k, kind in breaks:
        others = [b for b in breaks if b[0] != k]
        radius = policy.ambiguity_radius_days
        nearby = range(max(possible.start, k-radius), min(possible.stop, k+radius+1))
        scores = dict((b, gain) for gain, b in candidates(x, y, others, nearby, effect, policy))
        best_other = max((gain for (_, other), gain in scores.items() if other != kind), default=0)
        gain = scores.get((k, kind))
        ambiguous[k] = gain is not None and best_other >= policy.ambiguity_gain_ratio * gain
    _, coefs, fitted = regression(x, y, breaks)
    return fitted + offset, breaks, coefs, ambiguous


def analyse_run(rows, policy):
    actual = [row["actual"] for row in rows]
    _, seasonal = weekly_components(actual)
    adjusted = np.asarray(actual) - seasonal
    return analyse_adjusted_run(rows, adjusted, policy)


def analyse_adjusted_run(rows, adjusted, policy):
    fitted, breaks, coefficients, ambiguous = fit_segments(adjusted, policy)
    for row, value in zip(rows, fitted):
        row.update(baseline=float(value), unavailable_reason=None)

    def period(a, b):
        return {"start": rows[a]["date"], "end": rows[b-1]["date"], "observed_days": b-a}

    findings = []
    limits = [0, *(day for day, _ in breaks), len(rows)]
    slope = float(coefficients[1])
    for i, (day, kind) in enumerate(breaks):
        delta = float(coefficients[2+i])
        after = float(fitted[day])
        finding = {"date": rows[day]["date"], "change_type": "ambiguous" if ambiguous[day] else kind,
                   "fitted_model": kind, "direction": "up" if delta > 0 else "down",
                   "before": period(limits[i], day), "after": period(day, limits[i+2])}
        if kind == "level_shift":
            # Left and right fitted limits at the same boundary isolate the step from daily slope.
            before = after - delta
            finding["level"] = {"before": before, "after": after, "difference": delta,
                                "absolute_difference": abs(delta),
                                "percentage": 100 * delta / before if before > 0 else None,
                                "percentage_reason": None if before > 0 else "Previous fitted level is nonpositive."}
            explanation = f"Fitted attention shifted from {before:,.2f} to {after:,.2f} daily views at the boundary."
        else:
            finding["trend"] = {"before": slope, "after": slope+delta, "difference": delta}
            explanation = f"The fitted slope changed from {slope:+,.2f} to {slope+delta:+,.2f} daily views per day."
            slope += delta
        if ambiguous[day]:
            explanation += " A nearby alternative fits almost as well; the type is uncertain."
        findings.append({**finding, "explanation": explanation})
    return findings


def analyze_change_points(payload: dict, policy: Policy = Policy(), adjusted=None):
    _, _, values = read_calendar(payload)
    days = [{"date": r["date"], "actual": v, "baseline": None,
             "unavailable_reason": "Missing observation." if v is None else "Run shorter than 42 observed days."}
            for v, r in zip(values, payload["observations"], strict=True)]
    findings = []
    eligible = 0
    for observed, members in groupby(days, key=lambda d: d["actual"] is not None):
        if observed:
            rows = list(members)
            if len(rows) >= policy.min_run:
                if adjusted is None:
                    findings.extend(analyse_run(rows, policy))
                else:
                    signal = np.array([adjusted[row["date"]] for row in rows])
                    findings.extend(analyse_adjusted_run(rows, signal, policy))
                eligible += len(rows)
    return {"method_version": policy.version, "retrospective": True,
            "settings": {**asdict(policy), "weekly_adjustment": {**STL_SETTINGS, **FIT_SETTINGS},
                         "outlier_protection": "centered median of three with linear endpoint continuation"},
            "eligible_days": eligible, "observed_days": sum(v is not None for v in values),
            "status": "insufficient_history" if not eligible else "changes_detected" if findings else "no_changes",
            "days": days, "findings": findings, "quality": payload["quality"], "warnings": payload["warnings"]}
