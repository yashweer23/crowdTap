"""Synthetic discovery fixtures. The optional integration check needs an empty disposable DB."""
import asyncio
from datetime import date, timedelta
import sys
from unittest.mock import patch

from app.analytics.discovery import boards, measure
from checks.phase5_check import fixture

END = date(2020, 1, 28)
SURGE = [800]*22 + [2400] + [800]*5
GROWTH = [200]*7 + [220]*7 + [250]*7 + [300]*7


def rankings():
    missing = SURGE.copy()
    missing[8] = None
    samples = {
        "Routine": [100, 100, 100, 900, 100, 100, 100]*4,  # Saturdays
        "Surge": SURGE, "Growth": GROWTH, "Tiny": [1]*27 + [5], "Missing": missing,
    }
    evaluated = []
    for i, (name, values) in enumerate(samples.items(), 1):
        days, spike, momentum = measure(fixture(values), END)
        assert days == (6 if name == "Missing" else 7)
        evaluated.append(dict(title=name, page_id=i, project="en.wikipedia", category="Synthetic",
                              snapshot_id=str(i), spike=spike, momentum=momentum))
    result = boards(evaluated)
    assert [s["title"] for s in result["spikes"]] == ["Surge"]
    assert [s["title"] for s in result["momentum"]] == ["Growth"]
    spike, growth = result["spikes"][0], result["momentum"][0]
    assert spike["peak_date"] == "2020-01-23" and spike["observed"] == 2400
    assert (spike["expected"], spike["excess"], spike["uplift_pct"]) == (800, 1600, 200)
    assert growth["weekly_medians"] == [200, 220, 250, 300]
    assert (growth["gain"], growth["growth_pct"], growth["latest_change"], growth["acceleration"]) == (100, 50, 50, 20)
    print("Five synthetic calendars passed both discovery rankings.")


async def integrity():
    import httpx
    from sqlalchemy import select
    from app.db.models import DiscoveryRun, Topic, DatasetSnapshot
    from app.db.session import SessionFactory
    from app.discovery import refresh
    from app.main import app
    from app.services.discovery import Catalogue

    async with SessionFactory() as session:
        for table in (DiscoveryRun, Topic, DatasetSnapshot):
            if await session.scalar(select(table).limit(1)):
                raise RuntimeError("This check writes synthetic data. Use a fresh disposable database.")

    catalogue = Catalogue(version="synthetic-v1", categories={
        "Technology": ["Surge", "Alias"], "Sports": ["Growth", "Unavailable"]})
    requests = []
    offline = False

    def provider(request):
        requests.append(request)
        if offline:
            return httpx.Response(502)
        if request.url.host == "en.wikipedia.org":
            q = request.url.params
            name = q.get("titles", "Surge")
            page = {"pageid": {"Surge": 1, "Alias": 3, "Growth": 2, "Unavailable": 4}[name],
                    "ns": 0, "title": name}
            result = {"pages": [page]}
            if name == "Unavailable":
                page["missing"] = True
            if name == "Alias":
                page["redirect"] = True
            if "pageids" in q:
                result["redirects"] = [{"from": "Alias", "to": "Surge"}]
            return httpx.Response(200, json={"query": result})
        name = request.url.path.split("/")[-4]
        values = {"Surge": SURGE, "Growth": GROWTH}[name]
        return httpx.Response(200, json={"items": [
            {"project": "en.wikipedia", "article": name, "access": "all-access", "agent": "user",
             "granularity": "daily", "timestamp": f"202001{i:02}00", "views": count}
            for i, count in enumerate(values, 1)]})

    transport = httpx.MockTransport(provider)
    with patch.object(Catalogue, "load", return_value=catalogue), patch(
            "app.services.discovery.default_cutoff", return_value=END) as cutoff:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://fixture/api/v1/") as api:
            async def read():
                return (await api.get("discovery")).raise_for_status().json()

            assert (await read())["state"] == "pending"
            assert await refresh(END, transport=transport) == "published"
            calls = len(requests)
            assert await refresh(END, retry=True, transport=transport) == "skipped"
            previous = await read()
            assert previous["partial"] and not previous["stale"] and previous["evaluated"] == 2
            assert previous["size"] == 3 and len(previous["topics"]) == 4 and len(requests) == calls
            offline = True
            cutoff.return_value = END + timedelta(days=1)
            assert await refresh(cutoff.return_value, transport=transport) == "failed"
            calls = len(requests)
            with patch("app.providers.wikipedia.WikipediaProvider._request") as resolve, patch(
                    "app.providers.pageviews.PageviewProvider.fetch") as fetch:
                # No refresh may be launched by either feed read or following an Explore link.
                for category, board in (("Technology", "spikes"), ("Sports", "momentum")):
                    current = await read()
                    assert current["stale"] and current["last_failure"]["cutoff"] == "2020-01-29"
                    assert current["period"]["end"] == "2020-01-28" and current[board] == previous[board]
                    row, = [r for r in current[board] if r["category"] == category]
                    saved = (await api.get("datasets/"+row["snapshot_id"])).raise_for_status().json()
                    assert saved["payload"]["requested_range"] == current["period"]
                resolve.assert_not_called()
                fetch.assert_not_called()
            assert len(requests) == calls
    async with SessionFactory() as session:
        runs = (await session.scalars(select(DiscoveryRun).order_by(DiscoveryRun.cutoff))).all()
        assert [(r.state, r.attempts) for r in runs] == [("published", 1), ("failed", 1)]
    print("PostgreSQL fixture passed. One publication, duplicate skipped, failed next cutoff, zero read-time calls.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--postgres"]:
        asyncio.run(integrity())
    else:
        rankings()

