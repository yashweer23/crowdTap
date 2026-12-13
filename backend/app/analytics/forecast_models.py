"""Fixed specifications. This module receives dated training observations only."""
from datetime import date, timedelta
from math import ceil, isfinite, sqrt
from statistics import NormalDist
import warnings
from time import perf_counter

import numpy as np
import pandas as pd
from statsmodels.tsa.exponential_smoothing.ets import ETSModel
from statsmodels.tsa.statespace.sarimax import SARIMAX

HORIZONS = (7, 30, 60, 90)
DAY = timedelta(days=1)
LAST = "last_value_naive"
WEEKLY = "weekly_seasonal_naive"
ETS = "ets"
SARIMA = "sarima"
MODELS = (LAST, WEEKLY, ETS, SARIMA)  # simplicity order
PROPHET = "prophet"
XGBOOST = "xgboost"
ADVANCED = (PROPHET, XGBOOST)
NAMES = {PROPHET: "Prophet", XGBOOST: "XGBoost", LAST: "Last-value naive", WEEKLY: "Weekly seasonal naive", ETS: "ETS", SARIMA: "SARIMA"}
MIN_HISTORY = {PROPHET: 56, XGBOOST: 56, LAST: 1, WEEKLY: 7, ETS: 28, SARIMA: 42}
TRAIN_LIMIT = 365
ITERATIONS = 60
MIN_ERRORS = 20
LEVELS = (80, 95)
Z = {level: NormalDist().inv_cdf(0.5 + level / 200) for level in LEVELS}
INTERVAL_METHOD = {
    PROPHET: "Gaussian observation noise conditional on the fitted trend and weekly pattern",
    XGBOOST: "Lead-specific recursive errors from a training-only prefix fit",
    LAST: "Lead-specific historical absolute errors",
    WEEKLY: "Lead-specific historical absolute errors",
    ETS: "ETS additive Gaussian observation forecast variance",
    SARIMA: "SARIMA Gaussian state-space observation forecast variance",
}
Training = dict[date, int | None]


def trailing_values(training: Training, origin: date):
    values = []
    for lag in range(TRAIN_LIMIT):
        value = training.get(origin - lag * DAY)
        if value is None:
            break
        values.append(value)
    return values[::-1]


def empirical_radii(errors):
    n = len(errors)
    if n < MIN_ERRORS:
        return None
    return {level: errors[ceil((n+1) * level / 100)-1] for level in LEVELS}


def baseline(training, origin, horizon, period):
    """Build calibration forecasts from earlier cutoffs, keeping only observed targets."""
    calendar = [training.get(origin - i * DAY) for i in reversed(range(min(len(training), TRAIN_LIMIT)))]
    prior = [i for i in range(period - 1, len(calendar) - 1)
             if None not in calendar[i-period+1:i+1]]
    pattern = calendar[-period:]
    for lead in range(1, horizon+1):
        phase = (lead-1) % period
        errors = sorted(abs(calendar[i+lead] - calendar[i-period+1+phase])
                        for i in prior if i+lead < len(calendar) and calendar[i+lead] is not None)
        yield pattern[phase], empirical_radii(errors), len(errors)


def statistical(values, horizon, model, timing):
    """A single fit per cutoff. Standardization uses only this contiguous training tail."""
    y = np.asarray(values, dtype=float)
    center, scale = y.mean(), y.std()
    if scale == 0:
        return None, "The training run is constant. Statistical fitting needs variation."
    series = (y - center) / scale
    if model == ETS:
        spec = ETSModel(pd.Series(series), error="add", trend="add", seasonal="add",
                        seasonal_periods=7, initialization_method="heuristic")
    else:
        if np.ptp(y[7:] - y[:-7]) == 0:
            return None, "Weekly differences are constant, so the SARIMA innovation variance is unidentified."
        spec = SARIMAX(series, order=(1, 0, 0), seasonal_order=(0, 1, 0, 7), trend="c")
    fit = spec.fit(maxiter=ITERATIONS, disp=False)
    if not fit.mle_retvals.get("converged", False):
        return None, f"{NAMES[model]} did not converge within the optimization budget."
    if not np.all(np.isfinite(fit.params)) or not isfinite(fit.llf):
        return None, "The fitted parameters or likelihood were nonfinite."
    timing["prediction_start"] = perf_counter()
    means = np.asarray(fit.forecast(steps=horizon)) * scale + center
    if means.shape != (horizon,) or not np.isfinite(means).all():
        return None, "The model returned incomplete or nonfinite predictions."
    try:
        if model == ETS:
            distribution = fit.get_prediction(start=len(y), end=len(y)+horizon-1, method="exact")
        else:
            distribution = fit.get_forecast(steps=horizon)
        variances = np.asarray(distribution.var_pred_mean)
        if variances.shape != (horizon,):
            variances = np.full(horizon, np.nan)
    except (ValueError, ArithmeticError, RuntimeError, np.linalg.LinAlgError):
        # The point forecast remains usable when prediction variance is unavailable.
        variances = np.full(horizon, np.nan)
    rows = []
    for point, variance in zip(means, variances, strict=True):
        radii = None
        if isfinite(variance) and variance > 0:
            sd = sqrt(variance) * float(scale)
            radii = {level: Z[level] * sd for level in LEVELS}
        rows.append((float(point), radii, None))
    return rows, None


def _forecast(training: Training, horizon: int, model: str, timing):
    """Forecast from the last training date without access to evaluation outcomes."""
    if horizon not in HORIZONS or model not in MODELS + ADVANCED or not training:
        raise ValueError("Unsupported horizon, model or empty training calendar.")
    origin = max(training)
    values = trailing_values(training, origin)
    output = {"model": model, "points": [], "reason": None, "training_days": len(values),
              "interval_method": INTERVAL_METHOD[model]}
    if not values:
        return {**output, "reason": "The forecast origin has no observed count."}
    if len(values) < MIN_HISTORY[model]:
        return {**output, "reason": f"{NAMES[model]} needs {MIN_HISTORY[model]} consecutive days through the origin. "
                                     f"Only {len(values)} available."}
    if model in (WEEKLY, LAST):
        timing["prediction_start"] = perf_counter()
        rows = baseline(training, origin, horizon, MIN_HISTORY[model])
    elif model in ADVANCED:
        if min(values) == max(values):
            return {**output, "reason": f"{NAMES[model]} needs variation in the training run."}
        try:
            from app.analytics.advanced import prophet_forecast, xgb_forecast
            run = prophet_forecast if model == PROPHET else xgb_forecast
            rows = run(values, origin, horizon, timing)
            if len(rows) != horizon or not all(isfinite(row[0]) for row in rows):
                raise ValueError("Invalid prediction")
        except (ImportError, OSError):
            return {**output, "reason": f"{NAMES[model]} is unavailable. Install the advanced extra and its runtime libraries."}
        except TimeoutError:
            return {**output, "reason": f"{NAMES[model]} exceeded the fit deadline."}
        except Exception as exc:
            # Optional native libraries can surface model-specific exceptions.
            return {**output, "reason": f"{NAMES[model]} could not fit or predict reliably ({type(exc).__name__})."}
    else:
        # Keep optimizer failures local to this model and this origin.
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                rows, failure = statistical(values, horizon, model, timing)
        except (ValueError, ArithmeticError, RuntimeError, np.linalg.LinAlgError):
            return {**output, "reason": f"{NAMES[model]} could not fit this training run reliably."}
        if failure:
            return {**output, "reason": failure}
    for lead, (point, radii, support) in enumerate(rows, 1):
        bounds = None
        reason = None
        if radii and all(isfinite(point + r) and isfinite(point - r) for r in radii.values()):
            bounds = {str(level): {"lower": max(0, point-r), "upper": max(0, point+r)}
                      for level, r in radii.items()}
        elif support is not None:
            reason = f"Only {support} historical errors for lead {lead}. At least {MIN_ERRORS} required."
        else:
            reason = "No finite, positive predictive variance for this lead."
        output["points"].append({"date": (origin + lead*DAY).isoformat(), "lead": lead,
                                 "prediction": max(0, point), "bounds": bounds,
                                 "interval_reason": reason, "calibration_count": support})
    return output

def forecast(training: Training, horizon: int, model: str, costs=None):
    """Record wall time outside the deterministic forecast and scoring data."""
    start = perf_counter()
    timing = {}
    result = _forecast(training, horizon, model, timing)
    end = perf_counter()
    if costs is not None:
        boundary = timing.get("prediction_start", end)
        costs[model]["fit_ms"] += 1000 * (boundary - start)
        costs[model]["prediction_ms"] += 1000 * (end - boundary)
        costs[model]["failures"] += int(result["reason"] is not None)
    return result
