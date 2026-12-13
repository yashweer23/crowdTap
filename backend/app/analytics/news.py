"""Deterministic ranking of normalized, in-window headline metadata."""
from datetime import date
import re
import unicodedata
from urllib.parse import parse_qsl, urlsplit

VERSION = "headline-proximity-v1"


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def url_key(url):
    parts = urlsplit(url)
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"})
    return parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/"), tuple(query)


def rank_articles(items, title, query, peak: date):
    name, _, detail = title.partition("(")
    base = words(name)
    qualifiers = set(words(detail)) - {"the", "of", "in", "and"}
    phrase = words(query)
    ranked = []
    for item in items:
        tokens = words(item["headline"])
        normalized = " ".join(tokens)
        def matched(term):
            return bool(term) and f" {' '.join(term)} " in f" {normalized} "
        named, alias = matched(base), matched(phrase)
        if not (named or alias):
            continue
        detail_hits = sorted(qualifiers.intersection(tokens))
        # A bare disambiguated name is weaker than a qualified match, even on peak day.
        qualified = bool(named and detail_hits)
        strength = (qualified, alias and (not qualifiers or phrase != base), named, len(detail_hits))
        why = f"Matched “{query if alias else name.strip()}”"
        if detail_hits:
            why += " with " + ", ".join(detail_hits)
        elif qualifiers and named:
            why += " (article qualifier absent, ambiguous match)"
        offset = (date.fromisoformat(item["seen_at"][:10]) - peak).days
        when = "on the peak date" if not offset else (
            f"{abs(offset)} day{'s' if abs(offset) != 1 else ''} {'before' if offset < 0 else 'after'} the peak")
        key = (*(-v for v in strength), abs(offset), item["seen_at"], normalized, item["url"], item["headline"])
        ranked.append((key, normalized, {**item, "reason": f"{why}. Indexed {when}."}))

    seen_titles, urls, result = set(), set(), []
    for _, title_key, item in sorted(ranked, key=lambda row: row[0]):
        key = url_key(item["url"])
        if key in urls or title_key in seen_titles:
            continue
        urls.add(key)
        seen_titles.add(title_key)
        result.append(item)
    return result

