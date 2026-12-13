"""Three independent retrospective findings from one validated daily calendar."""
from datetime import date, timedelta
from statistics import median

import numpy as np

from app.analytics.anomalies import MIN_RUN, VERSION as WEEKLY_VERSION, analyze_anomalies
from app.analytics.change_points import Policy, analyse_adjusted_run

VERSION = "weekly-lifecycle-v1"
WEEKS = 6
DIRECTION_STEPS = 4
STEP_FLOOR = 1
ABS_CHANGE = 10
REL_CHANGE = .10
PERCENT_FLOOR = 10
WINDOW = 14
MIN_EXCESS = 10
RETURN_RATIO = .20
RETAIN_RATIO = .30
RETURN_VIEWS = 5
SEASON_RANGE = 5
NOISE_MULTIPLE = 2
DAY = timedelta(days=1)
THRESHOLDS = dict(min_run_days=MIN_RUN, weeks=WEEKS, direction_steps=DIRECTION_STEPS,
                  min_week_step=STEP_FLOOR, absolute_change=ABS_CHANGE, relative_change=REL_CHANGE,
                  minimum_percentage_base=PERCENT_FLOOR, reference_days=WINDOW, minimum_peak_excess=MIN_EXCESS,
                  temporary_max_abs_ratio=RETURN_RATIO, retained_min_ratio=RETAIN_RATIO,
                  return_absolute_tolerance=RETURN_VIEWS, min_seasonal_range=SEASON_RANGE,
                  seasonal_noise_multiple=NOISE_MULTIPLE)


def span(rows):
    return {"start": rows[0]["date"], "end": rows[-1]["date"]}


def baseline(run, changes=None):
    recent = run[-7*WEEKS:]
    weeks = []
    for offset in range(0, len(recent), 7):
        week = recent[offset:offset+7]
        weeks.append({**span(week), "median": median(r["adjusted"] for r in week)})
    levels = [week["median"] for week in weeks]
    first, last = levels[0], levels[-1]
    delta = last-first
    pct = 100*delta/first if first >= PERCENT_FLOOR else None
    threshold = max(ABS_CHANGE, REL_CHANGE*first) if pct is not None else ABS_CHANGE
    steps = [b-a for a, b in zip(levels, levels[1:])]
    up = sum(s >= STEP_FLOOR for s in steps)
    down = sum(s <= -STEP_FLOOR for s in steps)
    if changes is None:
        changes = analyse_adjusted_run(run, np.array([r["adjusted"] for r in run]), Policy())
    changes = [c for c in changes if c["after"]["end"] >= recent[0]["date"]]
    plateau = next((c for c in reversed(changes) if c["change_type"] == "level_shift"
                    and c["direction"] == "up" and c["after"]["end"] == run[-1]["date"]
                    and max(levels[-2:])-min(levels[-2:]) < STEP_FLOOR
                    and c["date"] <= weeks[-2]["start"]), None)
    label = "Mixed evidence"
    if np.ptp(levels) < threshold:
        label = "Stable attention"
    elif not plateau and delta >= threshold and up >= DIRECTION_STEPS and down == 0:
        label = "Sustained growth"
    elif delta <= -threshold and down >= DIRECTION_STEPS and up == 0:
        label = "Declining attention"
    message = f"Weekly adjusted medians moved from {first:,.1f} to {last:,.1f} daily views, with {up} rising and {down} falling transitions."
    if plateau:
        message += f" A higher plateau followed the estimated level shift on {plateau['date']}."
    return {"label": label, "summary": message, **span(recent), "weeks": weeks, "change": delta,
            "percentage": pct, "percentage_reason": None if pct is not None else "Starting level below 10 adjusted views.",
            "up_steps": up, "down_steps": down, "effect_threshold": threshold,
            "higher_plateau": bool(plateau), "change_points": changes}


def seasonality(run):
    # Every seventh observation falls on the same weekday within this continuous run.
    typical = [median(row["seasonal"] for row in run[i::7]) for i in range(7)]
    amplitude = max(typical)-min(typical)
    residuals = [r["residual"] for r in run]
    center = median(residuals)
    noise = median(abs(v-center) for v in residuals)
    flat = all(r["actual"] == run[0]["actual"] for r in run)
    supported = not flat and amplitude >= max(SEASON_RANGE, NOISE_MULTIPLE*noise)
    return {"label": "Weekly pattern present" if supported else "No material weekly pattern",
            "summary": "Every observed day in this run had the same count." if flat else
            f"Typical weekday components spanned {amplitude:,.1f} views. Residual MAD was {noise:,.1f}.",
            **span(run), "seasonal_range": amplitude, "residual_mad": noise, "observed_days": len(run)}


def reference(first, last, by_date, run, snapshot_end):
    dates = [first+i*DAY for i in range((last-first).days+1)]
    rows = [by_date[d.isoformat()] for d in dates if d.isoformat() in by_date]
    future = sum(d > snapshot_end for d in dates)
    missing = [r["date"] for r in rows if r["actual"] is None]
    usable = [r["adjusted"] for r in rows if run["start"] <= r["date"] <= run["end"]]
    return {"start": first.isoformat(), "end": last.isoformat(), "usable_days": len(usable),
            "future_days": future, "missing_dates": missing, "before_snapshot_days": len(dates)-len(rows)-future,
            "median": median(usable) if len(usable) == WINDOW else None}


def retention_ratio(pre, peak, post):
    excess = peak-pre
    if excess < MIN_EXCESS:
        return None, f"Peak excess must reach {MIN_EXCESS} adjusted views."
    return (post-pre)/excess, None


def spike(analysis, by_date):
    events = analysis["events"]
    event = next((e for e in reversed(events) if e["direction"] == "spike"), None)
    if event is None:
        return {"label": "No detected spike", "summary": f"No positive event detected across {analysis['eligible_days']} eligible days.",
                "event": None}
    run = next(r for r in analysis["runs"] if r["start"] <= event["start"] <= r["end"])
    first, last = (date.fromisoformat(event[k]) for k in ("start", "end"))
    snapshot_end = date.fromisoformat(analysis["days"][-1]["date"])
    before = reference(first-WINDOW*DAY, first-DAY, by_date, run, snapshot_end)
    after = reference(last+DAY, last+WINDOW*DAY, by_date, run, snapshot_end)
    peak = max((row for d,row in by_date.items() if event["start"] <= d <= event["end"]), key=lambda r:r["adjusted"])
    overlap = [e for e in events if e != event and any(e["start"] <= w["end"] and e["end"] >= w["start"]
                                                       for w in (before,after))]
    pre, post = before["median"], after["median"]
    ratio = reason = uplift = None
    label = "Mixed evidence"
    if pre is None or post is None:
        reason = (f"Reference coverage in the event run: {before['usable_days']}/{WINDOW} days before and "
                  f"{after['usable_days']}/{WINDOW} after. {after['future_days']} follow-up days extend beyond the snapshot; "
                  f"{len(after['missing_dates'])} follow-up observations are missing inside it.")
        if post is None:
            label = "Insufficient follow-up"
        message = reason
    else:
        uplift = post-pre
        ratio, reason = retention_ratio(pre, peak["adjusted"], post)
        tolerance = max(RETURN_VIEWS, REL_CHANGE*max(0,pre))
        if overlap:
            message = "Another detected event overlaps a reference window."
        elif reason:
            message = reason
        elif abs(ratio) <= RETURN_RATIO and abs(uplift) <= tolerance:
            label = "Temporary spike"
            message = f"Attention returned near its earlier baseline over the {WINDOW} days after the spike."
        elif ratio >= RETAIN_RATIO and uplift >= max(ABS_CHANGE, REL_CHANGE*max(0,pre)):
            label = "Elevated attention retained"
            message = f"The following {WINDOW} days retained {100*ratio:,.1f}% of the peak excess."
        else:
            message = "The post-event level falls outside the definitive retention rules."
    return {"label": label, "summary": message, "event": event, "before": before, "after": after,
            "peak_date": peak["date"], "peak": peak["adjusted"], "uplift": uplift, "ratio": ratio,
            "ratio_reason": reason, "overlaps": overlap}


def adjusted_event_analysis(payload, weekly=None):
    analysis = weekly if weekly is not None else analyze_anomalies(payload)
    days = analysis["days"]
    for row in days:
        row["adjusted"] = None if row["seasonal"] is None else row["actual"]-row["seasonal"]
    return analysis


def analyze_lifecycle(payload, analysis=None, changes=None):
    analysis = analysis if analysis is not None else adjusted_event_analysis(payload)
    days = analysis["days"]
    by_date = {r["date"]: r for r in days}
    end_run = next((r for r in analysis["runs"] if r["end"] == days[-1]["date"]), None)
    if end_run:
        run = days[-end_run["days"]:]
        direction, weekly = baseline(run, changes), seasonality(run)
    else:
        count = 0
        for r in reversed(days):
            if r["actual"] is None:
                break
            count += 1
        reason = "The requested end date is missing." if not count else f"The final uninterrupted run has {count} of {MIN_RUN} required days."
        direction = {"label": "Insufficient history", "summary": reason}
        weekly = {"label": "Insufficient history", "summary": reason}
    return {"method_version": VERSION, "retrospective": True, "thresholds": THRESHOLDS,
            "weekly_version": WEEKLY_VERSION, "change_version": Policy().version,
            "baseline": direction, "seasonality": weekly, "spike": spike(analysis, by_date),
            "days": [{k:r[k] for k in ("date", "actual", "adjusted")} for r in days],
            "quality": analysis["quality"], "warnings": analysis["warnings"]}
