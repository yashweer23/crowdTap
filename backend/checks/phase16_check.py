"""Labelled synthetic ArticleList boundary. No live traffic or production fallback."""
import asyncio
from datetime import UTC, date, datetime, timedelta

import httpx

from app.analytics.news import rank_articles
from app.core.errors import AppError
from app.providers.gdelt import search_articles

PEAK = date(2020, 2, 19)
TITLE = "Python (programming language)"


def headlines(peak):
    def row(day, title, path):
        return {"seendate": (peak+timedelta(days=day)).strftime("%Y%m%dT123000Z"),
                "title": title, "url": "https://fixture.example/"+path}
    return [
        row(0, "Python rescued from pond", "snake"),
        row(-1, "Python <b>programming</b> update", "release"),
        row(-2, "Python programming update!", "copy"),
        row(-2, "Python programming details", "release?utm_source=test"),
        row(4, "Python programming language news", "outside"),
        {**row(0, "Python programming link", "bad"), "url": "javascript:alert(1)"},
    ]


async def check():
    calls = []

    def reply(request):
        calls.append(request)
        assert request.url.host == "api.gdeltproject.org"
        params = request.url.params
        assert params["mode"] == "ArtList" and params["maxrecords"] == "50"
        if params["query"] == '"Python"':
            assert params["startdatetime"] == "20200216000000" and params["enddatetime"] == "20200222235959"
            return httpx.Response(200, json={"articles": headlines(PEAK)})
        if params["query"] == '"Timeout"':
            raise httpx.ReadTimeout("fixture")
        if params["query"] == '"Limit"':
            return httpx.Response(429)
        if params["query"] == '"Malformed"':
            return httpx.Response(200, json={"timeline": []})
        return httpx.Response(200, json={"articles": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        async def search(q, peak):
            return await search_articles(client, q, peak-timedelta(days=3), peak+timedelta(days=3))

        status, items, count = await search("Python", PEAK)
        assert status == "in_window" and count == 6
        ranked = rank_articles(items, TITLE, "Python", PEAK)
        assert ranked == rank_articles(reversed(items), TITLE, "Python", PEAK)
        assert [r["headline"] for r in ranked] == ["Python programming update", "Python rescued from pond"]
        assert ranked[0]["timestamp_label"] == "Seen by GDELT (UTC)" and "1 day before" in ranked[0]["reason"]
        assert "ambiguous" in ranked[1]["reason"]
        assert (await search("Old", date(2016, 6, 1)))[0] == "unsupported" and len(calls) == 1
        assert (await search("Historical", PEAK))[0] == "unverified"
        recent = datetime.now(UTC).date()-timedelta(days=6)
        assert (await search("Empty", recent))[0] == "empty"
        for term, code in (("Timeout", "news_timeout"), ("Limit", "news_rate_limited"), ("Malformed", "news_unusable")):
            try:
                await search(term, recent)
            except AppError as exc:
                assert exc.code == code
            else:
                raise AssertionError(term)
    print("Synthetic ArticleList ranking, timestamps, filters, coverage and failure states passed.")


if __name__ == "__main__":
    asyncio.run(check())

