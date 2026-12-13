"""Opt-in daily forecasts. Only the observed training tail crosses this boundary."""
from datetime import timedelta
from math import cos, sin, tau, isfinite
from time import perf_counter

import numpy as np
import pandas as pd

from app.analytics.forecast_models import MIN_ERRORS, MIN_HISTORY, XGBOOST, Z, empirical_radii

DAY = timedelta(days=1)
PROPHET_OPTIONS = dict(growth="linear", n_changepoints=5, changepoint_prior_scale=0.05,
                       weekly_seasonality=3, yearly_seasonality=False, daily_seasonality=False,
                       uncertainty_samples=0)
OPTIMIZER = dict(algorithm="LBFGS", iter=500, seed=15, timeout=3)
TREE_OPTIONS = dict(objective="reg:squarederror", tree_method="hist", device="cpu", max_depth=3,
                    eta=0.08, nthread=1, seed=15)
ROUNDS = 64


def prophet_forecast(values, origin, horizon, timing):
    from prophet import Prophet

    frame = pd.DataFrame({"ds": pd.date_range(end=origin, periods=len(values)), "y": values})
    model = Prophet(**PROPHET_OPTIONS)
    model.stan_backend.set_options(newton_fallback=False)
    model.fit(frame, **OPTIMIZER)
    timing["prediction_start"] = perf_counter()
    future = pd.DataFrame({"ds": pd.date_range(start=origin + DAY, periods=horizon)})
    predictions = model.predict(future)["yhat"].to_numpy()
    sigma = float(model.params["sigma_obs"].item()) * float(model.y_scale)
    radii = {level: z*sigma for level, z in Z.items()} if isfinite(sigma) and sigma > 0 else None
    return [(float(value), radii, None) for value in predictions]


def features(history, target):
    """history ends exactly one day before target, including for recursive steps."""
    angle = tau * target.weekday() / 7
    return [history[-1], history[-7], history[-14], sum(history[-7:])/7, sin(angle), cos(angle)]


def training_rows(values, first):
    rows = [features(values[i-14:i], first + i*DAY) for i in range(14, len(values))]
    return np.asarray(rows, dtype=np.float32), np.asarray(values[14:], dtype=np.float32)


def recursive_predictions(model, histories, starts, horizon):
    """Forecast independent paths in a batch. Each path owns its last 14 observations."""
    paths = [list(history[-14:]) for history in histories]
    for offset in range(horizon):
        rows = [features(history, start + offset*DAY) for history, start in zip(paths, starts, strict=True)]
        points = model.inplace_predict(np.asarray(rows, dtype=np.float32))
        if not np.isfinite(points).all():
            raise ValueError("Nonfinite XGBoost prediction")
        next_values = [max(0., float(p)) for p in points]
        for history, value in zip(paths, next_values, strict=True):
            history.append(value)
        yield next_values


def xgb_forecast(values, origin, horizon, timing):
    import xgboost as xgb

    first = origin - (len(values)-1)*DAY
    x, y = training_rows(values, first)

    def fit(n):
        matrix = xgb.DMatrix(x[:n-14], label=y[:n-14], nthread=1)
        return xgb.train(TREE_OPTIONS, matrix, num_boost_round=ROUNDS)

    # A separate, fixed prefix fit generates out-of-sample errors entirely before this origin.
    n = len(values)
    split = max(MIN_HISTORY[XGBOOST], n - horizon - MIN_ERRORS + 1)
    primary = fit(n)
    calibration = fit(split) if n - split >= MIN_ERRORS else None
    timing["prediction_start"] = perf_counter()
    points = recursive_predictions(primary, [values], [origin + DAY], horizon)
    errors = [[] for _ in range(horizon)]
    if calibration is not None:
        starts = range(split, n)
        paths = recursive_predictions(calibration, [values[i-14:i] for i in starts],
                                      [first + i*DAY for i in starts], min(horizon, n-split))
        for offset, forecasts in enumerate(paths):
            errors[offset] = sorted(abs(values[i+offset] - pred) for i, pred in zip(starts, forecasts)
                                    if i + offset < n)
    return [(prediction[0], empirical_radii(sample), len(sample))
            for prediction, sample in zip(points, errors, strict=True)]

