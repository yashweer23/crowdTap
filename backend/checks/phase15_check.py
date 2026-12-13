"""Synthetic daily observations only. Run with the advanced extra installed."""
from datetime import date
import json
from unittest.mock import patch

import numpy as np

from app.analytics import advanced
from app.analytics.forecast_models import ADVANCED, MODELS, XGBOOST
from app.analytics.forecasting import analyze_forecasting, advanced_comparison
from checks.phase5_check import fixture


def synthetic(n=168):
    return [45+i+[1, 0, 7, 3, 5, 21, 11][i % 7]+(i*17+i*i) % 13 for i in range(n)]


def run(values):
    matrices = []
    build = advanced.training_rows

    def capture(history, start):
        rows = build(history, start)
        if len(history) == len(values)-7:
            matrices.append(rows)
        return rows

    with patch.object(advanced, "training_rows", capture):
        result = analyze_forecasting(fixture(values), 7, advanced=True)
    assert len(matrices) == 1
    return result, matrices[0]


def leakage(values, original, features):
    changed = values[:-7] + [v+100 for v in values[-7:]]
    other, after = run(changed)
    for left, right in zip(features, after, strict=True):
        np.testing.assert_array_equal(left, right)
    assert original["selection"] == other["selection"]
    assert original["backtest"] == other["backtest"]
    a, b = (r["holdout"]["models"][XGBOOST]["points"] for r in (original, other))
    assert len(a) == 7
    for p, q in zip(a, b, strict=True):
        assert p["prediction"] == q["prediction"] and p["bounds"] == q["bounds"]
        assert p["error"] != q["error"]

    class Inspect:
        rows = []

        def inplace_predict(self, rows):
            self.rows.append(rows[0])
            return np.array([123.0])

    spy = Inspect()
    list(advanced.recursive_predictions(spy, [list(range(1, 15))], [date(2020, 1, 15)], 2))
    np.testing.assert_allclose(spy.rows[1][:4], [123, 9, 2, (sum(range(9, 15))+123)/7])


def comparison(result):
    json.dumps(result, allow_nan=False)
    assert result["backtest"]["scored_origins"] == 5
    for model in MODELS + ADVANCED:
        score = result["backtest"]["scores"][model]
        cost = result["selection_costs"][model]
        print(model, "MAE", score["mae"], "RMSE", score["rmse"], cost, score["reason"])
        assert score["origins"] == 5 and not cost["failures"], score["reason"]
        if model in ADVANCED:
            print(score["intervals"])
            assert score["intervals"]["95"]["denominator"] == 35
            for part in [*result["backtest"]["windows"], result["holdout"], result["forward"]]:
                assert len(part["models"][model]["points"]) == 7
                for p in part["models"][model]["points"]:
                    inner, outer = p["bounds"]["80"], p["bounds"]["95"]
                    assert 0 <= outer["lower"] <= inner["lower"] <= p["prediction"] <= inner["upper"] <= outer["upper"]
    print(result["selection"], result["advanced_comparison"])
    short = analyze_forecasting(fixture(synthetic(21)), 7, advanced=True)
    for model in ADVANCED:
        assert "56 consecutive" in short["forward"]["models"][model]["reason"]
        assert short["backtest"]["scores"][model]["mae"] is None
    assert short["forward"]["primary_model"] in MODELS
    zero = advanced_comparison({m: {"mae": int(m in ADVANCED)} for m in MODELS + ADVANCED})
    assert zero["percent_change"] is None and zero["mae_change"] == 1


if __name__ == "__main__":
    values = synthetic()
    result, features = run(values)
    comparison(result)
    leakage(values, result, features)
    print("Advanced fixture and cutoff isolation passed.")

