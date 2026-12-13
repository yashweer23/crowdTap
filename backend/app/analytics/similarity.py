"""Retrospective matching. Only the final, ordered episodes receive follow-up."""
from datetime import date, datetime, timedelta
from math import fsum, sqrt
from statistics import mean, pstdev

from app.analytics.explorer import AnalyticsError, SUPPORTED_POLICY, invalid

VERSION = "trajectory-v1"
LOOKBACK = 180
MAX_ARTICLES = 24
SNAPSHOTS_PER_ARTICLE = 6
MAX_MATCHES = 5
FOLLOW = 7
BAND = 2
MIN_SD = 1
MIN_RELATIVE_SD = 0.01
DAY = timedelta(days=1)
FILTERS = {"project": "en.wikipedia", "access": "all-access", "agent": "user", "granularity": "daily"}


def normalize(values):
    center, scale = mean(values), pstdev(values)
    if scale < max(MIN_SD, MIN_RELATIVE_SD*center):
        return None
    return [(v-center)/scale for v in values]


def distance(a, b, method):
    """Return RMS cost and zero-based alignment pairs. The denominator is always N."""
    n = len(a)
    if method == "euclidean":
        return sqrt(fsum((x-y)**2 for x, y in zip(a, b, strict=True))/n), [[i, i] for i in range(n)]
    if method != "dtw" or n != len(b):
        raise ValueError("Expected equal length windows and a supported method.")
    costs = {(-1, -1): 0.0}
    parent = {}
    for i, x in enumerate(a):
        for j in range(max(0, i-BAND), min(n, i+BAND+1)):
            # Stable precedence on equal predecessor costs: diagonal, up, left.
            prev = min(((i-1, j-1), (i-1, j), (i, j-1)), key=lambda p: costs.get(p, float("inf")))
            costs[i, j] = costs[prev] + (x-b[j])**2
            parent[i, j] = prev
    path = []
    pos = (n-1, n-1)
    while pos != (-1, -1):
        path.append(list(pos))
        pos = parent[pos]
    return sqrt(costs[n-1, n-1]/n), path[::-1]


def metadata(snapshot):
    data = snapshot["payload"]
    src = data["source"]
    if (snapshot["policy_version"] != SUPPORTED_POLICY or data["policy_version"] != SUPPORTED_POLICY
            or snapshot["content_hash"] != data["content_hash"]
            or any(src.get(k) != v for k, v in FILTERS.items())):
        raise invalid()
    return {"snapshot_id": snapshot["id"], "content_hash": snapshot["content_hash"],
            "captured_at": snapshot["created_at"], "title": src["source_title"],
            "project": src["project"], "page_id": src["page_id"]}


def values_at(snapshot, start, length):
    data = snapshot["payload"]
    offset = (start-date.fromisoformat(data["requested_range"]["start"])).days
    rows = data["observations"][offset:offset+length]
    if offset < 0 or len(rows) != length:
        raise invalid()
    for i, row in enumerate(rows):
        value = row["views"]
        if (row["date"] != (start+i*DAY).isoformat() or row["missing"] is not (value is None)
                or value is not None and (type(value) is not int or value < 0)):
            raise invalid()
    return [r["views"] for r in rows]


def query_window(snapshot, end, length):
    meta = metadata(snapshot)
    dates = snapshot["payload"]["requested_range"]
    start = end-(length-1)*DAY
    if length not in (14, 28) or start.isoformat() < dates["start"] or end.isoformat() > dates["end"]:
        raise AnalyticsError("short_query", "Choose 14 or 28 consecutive days inside this snapshot.")
    values = values_at(snapshot, start, length)
    gaps = [(start+i*DAY).isoformat() for i, v in enumerate(values) if v is None]
    if gaps:
        raise AnalyticsError("query_gaps", "Choose a complete window. Missing dates include " + ", ".join(gaps[:5]) + ".")
    z = normalize(values)
    if z is None:
        raise AnalyticsError("flat_query", "Flat or near-flat window. Scaling would amplify noise. Choose dates with "
                             "a daily standard deviation of at least one view and 1% of the mean.")
    return {**meta, "start": start.isoformat(), "end": end.isoformat(), "values": values, "z": z}


def window_starts(low, high, length):
    for offset in range((high-low).days+2-length):
        yield low+offset*DAY


def rank(query, references, method):
    """Scan only matching slices. Newest complete capture wins for an article and start day."""
    start = date.fromisoformat(query["start"])
    first = start-LOOKBACK*DAY
    length = len(query["values"])
    scope = {"start": first.isoformat(), "end": (start-DAY).isoformat(), "snapshots": 0,
             "examined": 0, "duplicates": 0, "gaps": 0, "flat": 0, "eligible": 0,
             "history_start": None, "history_end": None, "articles": 0}
    seen, articles, scored = set(), set(), []
    for ref in sorted(references, key=lambda s: (datetime.fromisoformat(s["created_at"]), s["id"]), reverse=True):
        meta = metadata(ref)
        identity = (meta["project"], meta["page_id"])
        if identity == (query["project"], query["page_id"]):
            continue
        articles.add(identity)
        scope["snapshots"] += 1
        dates = ref["payload"]["requested_range"]
        low = max(first, date.fromisoformat(dates["start"]))
        high = min(start-DAY, date.fromisoformat(dates["end"]))
        if low > high:
            continue
        scope["history_start"] = min(scope["history_start"] or low.isoformat(), low.isoformat())
        scope["history_end"] = max(scope["history_end"] or high.isoformat(), high.isoformat())
        for day in window_starts(low, high, length):
            key = (*identity, day)
            scope["examined"] += 1
            if key in seen:
                scope["duplicates"] += 1
                continue
            values = values_at(ref, day, length)
            if None in values:
                scope["gaps"] += 1
                continue
            seen.add(key)
            z = normalize(values)
            if z is None:
                scope["flat"] += 1
                continue
            score, path = distance(query["z"], z, method)
            scored.append((score, key, {**meta, "start": day.isoformat(), "end": (day+(length-1)*DAY).isoformat(),
                                        "values": values, "z": z, "distance": score, "alignment": path}))
    scope.update(articles=len(articles), eligible=len(scored))
    chosen = []
    for _, key, item in sorted(scored, key=lambda entry: (entry[0], entry[1])):
        if any(key[:2] == other[:2] and abs((key[2]-other[2]).days) < length//2 for other, _ in chosen):
            continue
        chosen.append((key, item))
        if len(chosen) == MAX_MATCHES:
            break
    return [item for _, item in chosen], scope


def attach_follow_up(matches, references, query_start):
    saved = {r["id"]: r for r in references}
    results = []
    for match in matches:
        ref = saved[match["snapshot_id"]]
        end = date.fromisoformat(match["end"])
        through = date.fromisoformat(ref["payload"]["requested_range"]["end"])
        days = []
        for lead in range(1, FOLLOW+1):
            day = end+lead*DAY
            if day >= query_start:
                break
            views = values_at(ref, day, 1)[0] if day <= through else None
            days.append({"date": day.isoformat(), "views": views, "missing": views is None,
                         "outside_snapshot": day > through})
        results.append({**match, "follow_up": days, "available": sum(not d["missing"] for d in days)})
    return results


def compare(query, references, method):
    matches, scope = rank(query, references, method)
    reason = None
    if not matches:
        if not scope["examined"]:
            reason = "No other monitored article has a long enough earlier window in the local snapshots."
        else:
            reason = "All earlier windows have missing days or too little daily variation to compare."
    return {"method_version": VERSION, "method": method, "length": len(query["values"]),
            "policy": {"lookback": LOOKBACK, "max_articles": MAX_ARTICLES,
                       "snapshots_per_article": SNAPSHOTS_PER_ARTICLE, "max_matches": MAX_MATCHES,
                       "min_sd": MIN_SD, "min_relative_sd": MIN_RELATIVE_SD,
                       "band": BAND if method == "dtw" else 0, "follow_days": FOLLOW,
                       "max_overlap_days": len(query["values"])//2},
            "query": query, "scope": scope, "reason": reason,
            "matches": attach_follow_up(matches, references, date.fromisoformat(query["start"]))}

