"""Horizon-specific rolling-origin selection, reserved evaluation and final refit."""
from datetime import date
from math import sqrt
from statistics import mean

from app.analytics.explorer import AnalyticsError, read_calendar
from app.analytics.forecast_models import (
    ADVANCED, DAY, ETS, HORIZONS, ITERATIONS, LAST, LEVELS, MIN_ERRORS, MIN_HISTORY, MODELS,
    NAMES, SARIMA, TRAIN_LIMIT, WEEKLY, forecast,
)

VERSION = "rolling-selection-v3"
CAP = 5
MIN_FOLDS = 2
TIE_FRACTION = 0.01
LEAD_GROUPS = ((1, 7), (8, 30), (31, 60), (61, 90))


def weekly_scale(train):
    diffs = [abs(v - train[d-7*DAY]) for d, v in train.items()
             if v is not None and train.get(d-7*DAY) is not None]
    scale = mean(diffs) if diffs else None
    reason = "No observed training pairs seven days apart." if not diffs else (
        "Weekly training scale is zero." if scale == 0 else None)
    return {"value": scale, "pairs": len(diffs), "reason": reason}


def schedule(dates, values, h):
    # Reserve the most recent complete target block with a calendar date before it.
    # Selection depends only on availability, never on prediction errors.
    n = len(values)
    hold = next((i for i in range(n-h, 0, -1) if None not in values[i:i+h]), None)
    scored, skipped = [], []
    eligible = 0

    def skip(i, stop, why):
        skipped.append({"origin": dates[i-1].isoformat(), "start": dates[i].isoformat(),
                        "end": dates[stop-1].isoformat(), "reason": why})

    if hold is not None:
        for i in range(hold+h, n, h):
            skip(i, min(n, i+h), "Trailing dates after the latest complete holdout; no complete evaluation window.")
    end = hold if hold is not None else n
    for i in range(end-h, 0, -h):
        if None in values[i:i+h]:
            skip(i, i+h, "Missing actual in the evaluation window.")
        elif i < 7 or None in values[i-7:i]:
            skip(i, i+h, "Incomplete final training week; paired comparison unavailable.")
        else:
            eligible += 1
            if len(scored) < CAP:
                scored.append(i)
            else:
                skip(i, i+h, "Older than the five most recent eligible origins.")
    return hold, sorted(scored), sorted(skipped, key=lambda w: w["start"]), eligible


def interval_metrics(points):
    """Use the dates with issued intervals as denominator, and disclose all target counts."""
    available = [p for p in points if p["bounds"] is not None]
    result = {}
    for level in LEVELS:
        intervals = [p["bounds"][str(level)] for p in available]
        hits = sum(b["lower"] <= p["actual"] <= b["upper"] for p, b in zip(available, intervals))
        result[str(level)] = {
            "covered": hits, "denominator": len(available), "targets": len(points),
            "coverage": hits/len(available) if available else None,
            "mean_width": mean(b["upper"] - b["lower"] for b in intervals) if intervals else None,
        }
    return result


def metrics(points, scaled, origins, reason=None, scale_reason=None):
    errors = [p["error"] for p in points]
    groups = []
    for lo, hi in LEAD_GROUPS:
        group = [p for p in points if lo <= p["lead"] <= hi]
        if group:
            groups.append({"start": lo, "end": max(p["lead"] for p in group),
                           "intervals": interval_metrics(group)})
    return {
        "origins": origins, "predictions": len(errors),
        "mae": mean(map(abs, errors)) if errors else None,
        "rmse": sqrt(mean(e*e for e in errors)) if errors else None,
        "mase": mean(scaled) if scaled else None, "scaled_predictions": len(scaled),
        "reason": reason, "mase_reason": None if scaled else reason or scale_reason or "No positive training scale.",
        "intervals": interval_metrics(points), "lead_groups": groups,
    }


def evaluate(dates, values, i, h, candidates=MODELS, costs=None):
    training = dict(zip(dates[:i], values[:i]))
    scale = weekly_scale(training)
    models = {model: forecast(training, h, model, costs) for model in candidates}
    actuals = dict(zip(dates[i:i+h], values[i:i+h]))
    for output in models.values():
        points = output["points"]
        for point in points:
            actual = actuals[date.fromisoformat(point["date"])]
            point.update(actual=actual, error=actual - point["prediction"])
        scaled = [abs(p["error"])/scale["value"] for p in points] if scale["value"] else []
        output["scores"] = metrics(points, scaled, int(bool(points)), output["reason"], scale["reason"])
    return {"origin": dates[i-1].isoformat(), "start": dates[i].isoformat(), "end": dates[i+h-1].isoformat(),
            "scale": scale, "models": models}


def pooled_scores(windows, model):
    if not windows:
        return metrics([], [], 0, "No earlier eligible selection windows.")
    failed = [w for w in windows if w["models"][model]["reason"]]
    if failed:
        first = failed[0]
        reason = f"Excluded at {first['origin']}. {first['models'][model]['reason']}"
        # Retain successful per-origin evidence without ranking a partial aggregate.
        return metrics([], [], len(windows) - len(failed), reason)
    points, scaled = [], []
    for w in windows:
        fold = w["models"][model]["points"]
        points.extend(fold)
        scale = w["scale"]["value"]
        if scale:
            scaled.extend(abs(p["error"])/scale for p in fold)
    return metrics(points, scaled, len(windows))


def select_model(scores, origins, prefix):
    excluded = {model: scores[model]["reason"] for model in scores if scores[model]["reason"]}
    eligible = [m for m in scores if m not in excluded]
    winner = origins >= MIN_FOLDS and len(eligible) >= 2
    runner = None
    if winner:
        best = min(scores[m]["mae"] for m in eligible)
        # The relative margin collapses to exact ties at zero.
        tied = [m for m in eligible if scores[m]["mae"] <= best * (1 + TIE_FRACTION)]
        selected = tied[0]
        runner = min((m for m in eligible if m != selected), key=lambda m: scores[m]["mae"])
        reason = f"{NAMES[selected]} was selected on {origins} shared windows."
        if len(tied) > 1:
            reason += " Simpler models take priority within 1% of the lowest MAE."
        else:
            reason += " It had the lowest pooled MAE."
    else:
        selected = WEEKLY if len(prefix) >= 7 and None not in prefix[-7:] else LAST
        reason = (f"{NAMES[selected]} is the default. Selection requires two shared origins "
                  f"and two comparable models. {origins} shared origins available.")
    return {"selected_model": selected, "status": "winner" if winner else "default",
            "shared_origins": origins, "reason": reason, "excluded": excluded,
            "runner_up": runner, "runner_up_mae": scores[runner]["mae"] if runner else None}


def advanced_comparison(scores):
    def best(group):
        eligible = [m for m in group if scores[m]["mae"] is not None]
        return min(eligible, key=lambda m: scores[m]["mae"], default=None)

    reference, advanced = best(MODELS), best(ADVANCED)
    if not reference or not advanced:
        return {"reason": "Both groups need a candidate scored on every shared window.",
                "reference": reference, "advanced": advanced, "mae_change": None, "percent_change": None}
    base = scores[reference]["mae"]
    delta = scores[advanced]["mae"] - base
    return {"reference": reference, "advanced": advanced, "mae_change": delta,
            "percent_change": 100*delta/base if base else None,
            "reason": None if base else "Percentage change is undefined because the reference MAE is zero."}


def analyze_forecasting(payload: dict, horizon: int, advanced: bool = False):
    if horizon not in HORIZONS:
        raise AnalyticsError("invalid_horizon", "Choose a horizon of 7, 30, 60 or 90 calendar days.")
    start, end, values = read_calendar(payload)
    dates = [start + i*DAY for i in range(len(values))]
    hold, indices, skipped, eligible = schedule(dates, values, horizon)
    candidates = MODELS + ADVANCED if advanced else MODELS
    costs = {m: {"fit_ms": 0., "prediction_ms": 0., "failures": 0} for m in candidates}
    windows = [evaluate(dates, values, i, horizon, candidates, costs) for i in indices]
    scores = {m: pooled_scores(windows, m) for m in candidates}
    selection = select_model(scores, len(indices), values[:hold])
    selected = selection["selected_model"]

    # The reserved block can only evaluate the frozen choice. Manual views use the same fits.
    holdout = evaluate(dates, values, hold, horizon, candidates) if hold is not None else None
    training = dict(zip(dates, values))
    forecasts = {m: forecast(training, horizon, m) for m in candidates}
    primary = next((m for m in (selected, WEEKLY, LAST) if forecasts[m]["points"]), None)
    reason = forecasts[selected]["reason"]
    if primary is None:
        reason = "The snapshot end date has no observed count. A forward forecast requires that day."
    elif primary != selected:
        reason = f"{NAMES[selected]} was unavailable for the final fit. {reason} Using {NAMES[primary]}."
    elif selection["status"] == "default" and primary == LAST and not forecasts[WEEKLY]["points"]:
        reason = f"The last-value default uses the observed count on {end.isoformat()}. {forecasts[WEEKLY]['reason']}"
    specs = {ETS: "ETS(A,A,A), period 7", SARIMA: "(1,0,0)(0,1,0)[7] with intercept"}
    if advanced:
        from app.analytics.advanced import OPTIMIZER, PROPHET_OPTIONS, ROUNDS, TREE_OPTIONS
        specs.update(prophet={**PROPHET_OPTIONS, "optimizer": OPTIMIZER},
                     xgboost={**TREE_OPTIONS, "trees": ROUNDS, "lags": [1, 7, 14], "shifted_mean_days": 7,
                              "weekday": "sine/cosine", "multi_step": "recursive"})
    return {
        "advanced": advanced, "selection_costs": costs,
        "advanced_comparison": advanced_comparison(scores) if advanced else None,
        "method_version": VERSION, "horizon": horizon, "origin_cap": CAP,
        "settings": {"min_training_days": {m: MIN_HISTORY[m] for m in candidates}, "training_limit": TRAIN_LIMIT, "max_iterations": ITERATIONS,
                     "min_selection_origins": MIN_FOLDS, "tie_fraction": TIE_FRACTION, "simplicity_order": list(candidates),
                     "min_calibration_errors": MIN_ERRORS, "nominal_levels": list(LEVELS),
                     "specifications": specs},
        "history": [{"date": d.isoformat(), "actual": v} for d, v in training.items()],
        "quality": payload["quality"], "warnings": payload["warnings"], "selection": selection,
        "forward": {"origin": end.isoformat(), "primary_model": primary, "models": forecasts, "reason": reason},
        "backtest": {"eligible_origins": eligible, "scored_origins": len(indices), "skipped_count": len(skipped),
                     "windows": windows, "skipped": skipped, "scores": scores},
        "holdout": holdout,
        "holdout_reason": None if hold is not None else "No complete target block with a preceding training date.",
    }
