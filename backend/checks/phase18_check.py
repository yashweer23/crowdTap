"""Two synthetic fixture families. No provider access or forecasting."""
import asyncio
from datetime import date, timedelta
import math
import sys
from unittest.mock import patch
from uuid import UUID

from app.analytics import similarity as sim
from app.analytics.explorer import AnalyticsError
from app.analytics.preparation import prepare_dataset
from checks.phase4_check import fixture

QUERY = [0]*5 + [28] + [0]*8
COPY = [2*v+5 for v in QUERY]
SHIFT = [0]+QUERY[:-1]
TITLES = {1: "Python (programming language)", 2: "Inception", 3: "Microsoft",
          4: "Nvidia", 5: "iPhone", 6: "Serena Williams"}


def snapshot(key, page, values, start="2020-01-01"):
    days = [(date.fromisoformat(start)+timedelta(days=i)).isoformat() for i in range(len(values))]
    raw = fixture([(d, v) for d, v in zip(days, values) if v is not None])
    raw["source"].update(page_id=page, topic_id=str(UUID(int=page)), source_title=TITLES[page],
                         article_url="https://fixture.example/"+str(page), description="Synthetic shape check")
    raw.update(requested_range={"start": days[0], "end": days[-1]},
               status="partial" if None in values else "complete", origin="synthetic")
    for row in raw["observations"]:
        row["retrieved_at"] = "2021-01-01T00:00:00Z"
    payload = prepare_dataset(raw)
    return {"id": str(UUID(int=key)), "created_at": f"2021-02-{key:02}T00:00:00Z",
            "policy_version": payload["policy_version"], "content_hash": payload["content_hash"], "payload": payload}


def query():
    return snapshot(1, 1, QUERY, "2020-03-01")


def shapes():
    q = sim.query_window(query(), date(2020, 3, 14), 14)
    alias = snapshot(9, 1, COPY)
    alias["payload"]["source"]["source_title"] = "Synthetic alias"
    sources = [snapshot(2, 2, COPY), snapshot(3, 2, COPY+[5]), snapshot(4, 3, SHIFT),
               snapshot(5, 4, [0]*12+[14, 28]), snapshot(6, 5, [91]*14), alias]
    sources[0]["created_at"] = "2021-02-02T00:00:00Z"
    sources[1]["created_at"] = "2021-02-02T00:00:00.100Z"
    a = sim.compare(q, sources, "euclidean")
    b = sim.compare(q, sources[::-1], "dtw")
    assert a == sim.compare(q, sources[::-1], "euclidean")
    for r in [a, b]:
        assert [m["page_id"] for m in r["matches"]] == [2, 3, 4]
        assert r["matches"][0]["snapshot_id"] == sources[1]["id"]
        assert math.isclose(r["matches"][0]["distance"], 0, abs_tol=1e-12)
        assert r["scope"]["duplicates"] == 1 and r["scope"]["flat"] == 1 and r["scope"]["eligible"] == 4
    # Single peaks on different days have correlation -1/13 and RMS distance sqrt(28/13).
    assert math.isclose(a["matches"][1]["distance"], math.sqrt(28/13))
    assert b["matches"][1]["distance"] == 0 and [5, 6] in b["matches"][1]["alignment"]
    # Independent alignment: repeat the first zero on the left and the last zero on the right.
    cost, path = sim.distance([0, 1, 0, 0], [0, 0, 1, 0], "dtw")
    assert cost == 0 and path == [[0,0], [0,1], [1,2], [2,3], [3,3]]
    for values, code in (([1000]*13+[1001], "flat_query"), (QUERY[:-1]+[None], "query_gaps")):
        try:
            sim.query_window(snapshot(7, 1, values), date(2020, 1, 14), 14)
        except AnalyticsError as e:
            assert e.code == code
        else:
            raise AssertionError(code)
    print("Synthetic shapes passed. Euclidean / DTW by page:")
    for x, y in zip(a["matches"], b["matches"], strict=True):
        print(x["title"], x["start"], x["end"], x["distance"], y["distance"])


def leakage():
    q = sim.query_window(query(), date(2020, 3, 14), 14)
    def evaluate(tail):
        refs = [snapshot(2, 2, COPY+tail), snapshot(4, 3, SHIFT+[0, None, 90], "2020-02-14")]
        # Fix one disjoint matching block per reference. Tail edits cannot be another candidate.
        with patch.object(sim, "window_starts", side_effect=lambda low, high, length: [low]):
            return sim.compare(q, refs, "euclidean")["matches"]
    original, changed = evaluate([10]*7), evaluate([0, None, 500, None, 2, 3, 4])
    # Synthetic snapshots have different full-content hashes after a tail edit.
    def ranked(rows):
        return [(r["snapshot_id"], r["page_id"], r["start"], r["end"], r["distance"], r["alignment"]) for r in rows]
    assert ranked(original) == ranked(changed)
    assert original[0]["available"] == 7 and changed[0]["available"] == 5
    assert changed[0]["follow_up"][0]["views"] == 0 and changed[0]["follow_up"][1]["missing"]
    assert len(changed[1]["follow_up"]) == 2 and changed[1]["follow_up"][-1]["date"] == "2020-02-29"
    print("Cutoff and tail isolation passed. First match retained rank with 5/7 days.")


async def frozen():
    import httpx
    from datetime import datetime
    from sqlalchemy import select
    from app.db.models import DatasetSnapshot, SavedReport
    from app.db.session import SessionFactory
    from app.main import app
    from app.reporting.worker import claim, process

    async def save(s):
        async with SessionFactory.begin() as db:
            db.add(DatasetSnapshot(id=UUID(s["id"]), topic_id=UUID(s["payload"]["source"]["topic_id"]),
                                   created_at=datetime.fromisoformat(s["created_at"]), policy_version=s["policy_version"],
                                   content_hash=s["content_hash"], payload=s["payload"]))

    async with SessionFactory() as db:
        for table in (DatasetSnapshot, SavedReport):
            if await db.scalar(select(table).limit(1)):
                raise RuntimeError("Use an empty disposable PostgreSQL database for synthetic fixtures.")
    await save(query())
    await save(snapshot(2, 2, COPY+[0, None, 500, None, 2, 3, 4]))
    await save(snapshot(4, 3, SHIFT, "2020-02-01"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://fixture/api/v1/") as api:
        with patch("app.providers.wikipedia.WikipediaProvider._request") as wiki, patch(
                "app.providers.pageviews.PageviewProvider.fetch") as views:
            result = (await api.post("datasets/"+query()["id"]+"/similarity", json={"method":"dtw"})).raise_for_status().json()
            assert result["scope"]["self_excluded"] and len(result["matches"]) == 2
            assert result["matches"][0]["available"] == 5
            await save(snapshot(10, 6, QUERY, "2020-02-01"))
            with patch("app.api.similarity.compare", side_effect=AssertionError("Reranked")) as rank, patch(
                    "app.api.similarity.reference_pool", side_effect=AssertionError("Reopened pool")) as pool:
                assert (await api.get("similarity/"+result["id"])).raise_for_status().json() == result
                body = dict(action_id=str(UUID(int=18)), title="Synthetic trajectories", snapshot_ids=[query()["id"]],
                            similarity_id=result["id"])
                job = (await api.post("reports", json=body)).raise_for_status().json()
                await process(await claim())
                prefix = "reports/"+job["id"]
                detail = (await api.get(prefix)).raise_for_status().json()
                assert detail["state"] == "completed", detail["stage"]
                doc = (await api.get(prefix+"/exports/json")).raise_for_status().json()
                assert detail["report"] == doc and doc["sections"]["similarity"]["result"] == result
                md = (await api.get(prefix+"/exports/markdown")).raise_for_status().text
                assert "DTW" in md and "2020-01-15 0" in md and "2020-01-16 missing" in md
                assert all(r["content_hash"] in md for r in [result["query"], *result["matches"]])
                assert md.index("Inception") < md.index("Microsoft")
                rank.assert_not_called()
                pool.assert_not_called()
            wiki.assert_not_called()
            views.assert_not_called()
    print("PostgreSQL frozen result, later reference, worker, JSON and Markdown passed.", result["id"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--postgres"]:
        asyncio.run(frozen())
    else:
        shapes()
        leakage()

