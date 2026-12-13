"""Focused frozen-report checks. Uses synthetic material and no PostgreSQL or provider."""
import asyncio
from contextlib import ExitStack
import csv
from datetime import datetime
import io
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import httpx

os.environ.setdefault("POSTGRES_PASSWORD", "unused-fixture-setting")

from app.api import reports
from app.main import app
from app.reporting.demo_source import example
from app.reporting.exports import render


async def check():
    generated = example()
    # Round-trip through bytes, independent of the generator and its mutable input.
    saved = json.loads(json.dumps(generated, allow_nan=False))
    assert saved == json.loads(reports.DEMO.read_text())
    status = {k: saved[k] for k in ("title", "type", "articles", "requested_range", "included")}
    row = SimpleNamespace(id=saved["id"], created_at=datetime.fromisoformat(saved["created_at"]),
                          state="completed", stage="Completed", error=None, summary=status, payload=saved)

    class FrozenRowSession:
        async def execute(self, statement):
            assert {table.name for table in statement.get_final_froms()} == {"saved_reports"}
            return SimpleNamespace(one_or_none=lambda: row)

    app.dependency_overrides[reports.database] = FrozenRowSession
    try:
        with ExitStack() as guards:
            for target in ("app.reporting.generate.generate", "app.reporting.worker.generate",
                           "app.analytics.explorer.describe_dataset", "app.analytics.anomalies.analyze_anomalies",
                           "app.analytics.change_points.analyze_change_points", "app.analytics.lifecycle.analyze_lifecycle",
                           "app.analytics.decay.analyze_event_window", "app.analytics.forecasting.analyze_forecasting",
                           "app.analytics.comparison.compare_snapshots", "app.services.datasets.get_dataset",
                           "app.providers.pageviews.PageviewProvider.fetch", "app.providers.wikipedia.WikipediaProvider._request"):
                guards.enter_context(patch(target, side_effect=AssertionError("Recomputed during read: "+target)))
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://fixture") as client:
                prefix = "/api/v1/reports/"+saved["id"]
                async def get(path):
                    res = await client.get(path)
                    res.raise_for_status()
                    return res

                detail = (await get(prefix)).json()
                assert detail["report"] == saved == (await get(prefix+"/exports/json")).json()
                assert (await get("/api/v1/reports/demo")).json()["report"] == saved
                md = (await get(prefix+"/exports/markdown")).text
                csv_text = (await get(prefix+"/exports/observations")).text
                rows = list(csv.DictReader(io.StringIO(csv_text)))
                days = saved["snapshots"][0]["payload"]["observations"]
                assert len(rows) == len(days) == 95
                for day, exported in zip(days, rows, strict=True):
                    value = day["views"]
                    assert exported["pageviews"] == (str(value) if value is not None else "")
                    assert exported["date_utc"] == day["date"]
                    assert exported["missing"] == str(day["missing"]).lower()
                    assert exported["source_kind"] == "Synthetic demonstration"
                    assert f"| {day['date']} | {'Missing' if day['missing'] else value} |" in md
                assert days[0]["views"] == 0 and days[1]["missing"] and days[1]["views"] is None
                section = saved["sections"]["decay"]
                assert section["status"] == "limited" and section["result"]["fit"]["half_life"] is None
                assert section["result"]["crossing"]["elapsed_days"] == 1
                assert "plateau" in section["result"]["fit"]["reason"] and section["evidence"][1] in md
                assert (await client.get(prefix+"/exports/forecast")).status_code == 409
    finally:
        app.dependency_overrides.clear()


def forecast_csv():
    # Minimal labelled frozen export contract. No fitting is needed to exercise formatting.
    point = {"date": "2020-01-08", "lead": 1, "prediction": 0, "bounds": None, "interval_reason": "Short history"}
    forward = {"origin": "2020-01-07", "primary_model": "last_value_naive",
               "models": {"last_value_naive": {"points": [point]}}}
    scored = {**point, "actual": 3, "error": 3,
              "bounds": {"80": {"lower": 0, "upper": 3}, "95": {"lower": 0, "upper": 8}}}
    def historical(origin, target):
        return {"origin": origin, "models": {"last_value_naive": {"points": [{**scored, "date": target}]}}}
    data = {"horizon": 7, "forward": forward, "selection": {"selected_model": "ets"},
            "backtest": {"windows": [historical("2019-12-20", "2019-12-21")]},
            "holdout": historical("2019-12-31", "2020-01-01")}
    fixture = {"included": ["forecasting"], "sections": {"forecasting": {"result": data}},
               "synthetic_demo": True, "snapshots": [{"id": "fixture"}],
               "settings": {"forecast": {"inspected_model": "auto"}}}
    rows = list(csv.DictReader(io.StringIO(render(fixture, "forecast"))))
    assert [r["evaluation"] for r in rows] == ["forward", "backtest", "holdout"]
    assert rows[0]["actual"] == rows[0]["actual_minus_prediction"] == rows[0]["nominal_95_upper"] == ""
    assert rows[1]["nominal_80_lower"] == "0" and rows[2]["nominal_95_upper"] == "8"
    assert all(r["source_kind"] == "Synthetic demonstration" and r["selected_model"] == "ets"
               and r["forward_producer"] == "last_value_naive" for r in rows)


if __name__ == "__main__":
    asyncio.run(check())
    forecast_csv()
    print("Frozen detail, demo, Markdown, JSON and both CSV formats passed.")

