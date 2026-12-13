"""Retrospective, fixed-baseline decay on weekly-adjusted daily observations."""
from dataclasses import asdict, dataclass
from datetime import date
from math import log
from statistics import median

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import t as student_t

from app.analytics.explorer import AnalyticsError
from app.analytics.lifecycle import DAY, MIN_EXCESS, WINDOW, adjusted_event_analysis, reference


@dataclass(frozen=True)
class DecayPolicy:
    version: str = "fixed-baseline-decay-v1"
    reference_days: int = WINDOW
    max_followup: int = 42
    min_followup: int = 7
    min_peak_excess: int = MIN_EXCESS
    baseline_tolerance_views: int = 5
    baseline_tolerance_fraction: float = .10
    tail_days: int = 7
    plateau_fraction: float = .15
    flat_tail_range: float = .03
    min_observed_decline: float = .10
    amplitude_bounds: tuple = (.05, 3.)
    rate_bounds: tuple = (.001, 2.)
    bound_margin: float = .01
    max_normalized_rmse: float = .15
    max_evaluations: int = 150
    interval_level: float = .95


POLICY = DecayPolicy()


def event_windows(analysis, policy):
    days = analysis["days"]
    by_date = {r["date"]: r for r in days}
    index = {r["date"]: i for i, r in enumerate(days)}
    snapshot_end = date.fromisoformat(days[-1]["date"])
    windows = []
    events = analysis["events"]
    for i, event in enumerate(events):
        if event["direction"] != "spike":
            continue
        start = date.fromisoformat(event["start"])
        run = next(r for r in analysis["runs"] if r["start"] <= event["start"] <= r["end"])
        pre = reference(start-policy.reference_days*DAY, start-DAY, by_date, run, snapshot_end)
        previous = events[i-1] if i else None
        overlap = previous if previous and previous["end"] >= pre["start"] else None
        peak = max(days[index[event["start"]]:index[event["end"]]+1], key=lambda r: r["adjusted"])
        p = index[peak["date"]]
        # Exclusive stop; the next event's first day and the first gap are excluded.
        boundaries = [(len(days), "Snapshot end"), (p+policy.max_followup+1, "Maximum follow-up")]
        if run["end"] < days[-1]["date"]:
            boundaries.append((index[run["end"]]+1, "Missing observation"))
        if i+1 < len(events):
            boundaries.append((index[events[i+1]["start"]], "Next distinct anomaly"))
        stop, why = min(boundaries, key=lambda pair: pair[0])
        excess = peak["adjusted"]-pre["median"] if pre["median"] is not None else None
        windows.append({"start": event["start"], "end": event["end"], "peak_date": peak["date"],
                        "peak": peak["adjusted"], "excess": excess, "reference": pre, "overlap": overlap,
                        "window_end": days[stop-1]["date"], "end_reason": why,
                        "followup": stop-p-1, "sample_count": stop-p})
    return windows


def baseline_issue(event, pre_values, policy):
    baseline = event["reference"]["median"]
    if baseline is None:
        return "The 14 pre-event days are incomplete in the event’s uninterrupted run."
    if event["overlap"]:
        return "Another detected event overlaps the pre-event baseline window."
    tolerance = max(policy.baseline_tolerance_views, policy.baseline_tolerance_fraction * abs(baseline))
    mad = median(abs(v-baseline) for v in pre_values)
    drift = abs(median(pre_values[7:]) - median(pre_values[:7]))
    if max(mad, drift) > tolerance:
        return f"Unstable pre-event baseline (MAD {mad:.2f}, weekly median difference {drift:.2f} views)."
    if event["excess"] < policy.min_peak_excess:
        return f"Peak excess must reach {policy.min_peak_excess} adjusted views."
    return None


def decay_fit(values, baseline, excess, issue, policy):
    """Fit scaled amplitude and rate with B fixed. Scaling does not change least squares."""
    n = len(values)
    result = dict(status="Unreliable fit", reason=issue, amplitude=None, rate=None, half_life=None,
                  lower=None, upper=None, interval_reason=issue, rmse=None, fitted=[None]*n)
    def reject(reason, status="Unreliable fit"):
        result.update(status=status, reason=reason, interval_reason=reason)
        return result

    if issue:
        return result
    if n-1 < policy.min_followup:
        return reject(f"Only {n-1} post-peak days are available; {policy.min_followup} required.", "Insufficient follow-up")
    y = (np.asarray(values, dtype=float)-baseline)/excess
    tail = y[-policy.tail_days:]
    if median(tail) >= policy.plateau_fraction and np.ptp(tail) <= policy.flat_tail_range:
        return reject("The final seven days form a sustained elevated plateau above the fixed baseline.")
    if 1 - median(y[-3:]) < policy.min_observed_decline:
        return reject("The final three days show too little decline from the observed peak.")
    t = np.arange(n)
    def residual(params):
        a, k = params
        return a*np.exp(-k*t) - y
    lo, hi = np.array([policy.amplitude_bounds, policy.rate_bounds]).T
    opt = least_squares(residual, [1., .15], bounds=(lo, hi), max_nfev=policy.max_evaluations)
    if not opt.success or not np.isfinite(opt.x).all():
        return reject("The bounded exponential fit did not converge.")
    a, k = opt.x
    fitted = baseline+excess*a*np.exp(-k*t)
    rmse = float(np.sqrt(np.mean(opt.fun**2)))
    result.update(amplitude=float(a*excess), rate=float(k), rmse=rmse*excess, fitted=fitted.tolist())
    if np.any(opt.x <= lo*(1+policy.bound_margin)) or np.any(opt.x >= hi*(1-policy.bound_margin)):
        return reject("A fitted parameter is at or near its search bound.")
    if rmse > policy.max_normalized_rmse:
        return reject("Residual RMSE exceeds 15% of the observed peak excess.")
    try:
        covariance = np.linalg.inv(opt.jac.T @ opt.jac) * (opt.fun @ opt.fun)/(n-2)
        margin = student_t.ppf((1+policy.interval_level)/2, n-2)*np.sqrt(covariance[1,1])
    except np.linalg.LinAlgError:
        return reject("The decay rate is poorly identified; no finite upper half-life can be estimated.")
    if not np.isfinite(margin):
        return reject("The rate uncertainty is unavailable; no finite upper half-life can be estimated.")
    lower = float(log(2)/(k+margin))
    if k <= margin:
        reject("The rate interval reaches zero; no finite upper half-life can be estimated.")
        result["lower"] = lower
        return result
    half = float(log(2)/k)
    result.update(status="Extrapolated estimate" if half > n-1 else "Supported estimate",
                  half_life=half, lower=lower, upper=float(log(2)/(k-margin)), interval_reason=None)
    return result


def analyze_event_window(analysis, event_start=None, policy=POLICY):
    days = analysis["days"]
    events = event_windows(analysis, policy)
    event = next((e for e in events if e["start"] == event_start), None) if event_start else (events[-1] if events else None)
    if event_start is not None and event is None:
        raise AnalyticsError("unknown_spike", "No positive spike starts on that date in this snapshot.")
    response = {"method_version": policy.version, "settings": asdict(policy), "events": events,
                "selected": event, "crossing": None, "fit": None,
                "days": [{"date":r["date"], "adjusted":r["adjusted"], "fitted":None} for r in days]}
    if event is None:
        return response
    pre = event["reference"]
    pre_values = [r["adjusted"] for r in days if pre["start"] <= r["date"] <= pre["end"]]
    issue = baseline_issue(event, pre_values, policy)
    rows = [r for r in response["days"] if event["peak_date"] <= r["date"] <= event["window_end"]]
    values = [r["adjusted"] for r in rows]
    threshold = None if issue else pre["median"]+event["excess"]/2
    elapsed = next((t for t,v in enumerate(values) if t and threshold is not None and v <= threshold), None)
    response["crossing"] = {"threshold": threshold, "elapsed_days": elapsed, "date": rows[elapsed]["date"] if elapsed else None,
                            "reason": issue or (None if elapsed else f"Not observed within {event['followup']} days.")}
    fit = decay_fit(values, pre["median"], event["excess"], issue, policy)
    for r,v in zip(rows, fit.pop("fitted"), strict=True):
        r["fitted"] = v
    response["fit"] = fit
    return response


def analyze_decay(payload, event_start=None):
    analysis = adjusted_event_analysis(payload)
    return {**analyze_event_window(analysis, event_start), "warnings": analysis["warnings"], "quality": analysis["quality"]}
