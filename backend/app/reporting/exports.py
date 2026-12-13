"""All renderers consume a completed report, with no database or analytical imports."""
import csv
import io
import json
import re

from app.core.errors import AppError

FORMATS = {"markdown": ("md", "text/markdown"), "json": ("json", "application/json"),
           "observations": ("observations.csv", "text/csv"), "forecast": ("forecast.csv", "text/csv")}


def label(report):
    return "Synthetic demonstration" if report["synthetic_demo"] else "Wikimedia pageviews"


def md_text(value):
    return re.sub(r"([\\\[\]*_`<>|#])", r"\\\1", str(value).replace("\n", " "))


def markdown(r):
    lines = [f"# {md_text(r['title'])}", "", label(r), "",
             f"{r['requested_range']['start']} to {r['requested_range']['end']} UTC · {r['type']} report",
             "", f"Saved {r['created_at']} · {r['format_version']} · {r['id']}", "", "## Findings", ""]
    for item in r["findings"]:
        lines.append(f"- {md_text(item['text'])} [Evidence](#{item['section']})")
    lines += ["", "## Evidence", ""]
    for name in r["included"]:
        section = r["sections"][name]
        lines += [f'<a id="{name}"></a>', f"### {name.replace('_', ' ').title()}", "",
                  f"{section['status']} · {section['method_version']}", ""]
        lines.extend("- " + md_text(line) for line in section["evidence"])
        if name == "news":
            lines.append("")
            for rank, article in enumerate(section["result"]["articles"], 1):
                lines.append(f"{rank}. [{md_text(article['headline'])}](<{article['url']}>) "
                             f"· {article['domain']} · {article['timestamp_label']} {article['seen_at']} "
                             f"· {md_text(article['reason'])}")
        lines.append("")
    lines.extend(["## Sources and limitations", "", "Pageviews count visits. Missing dates are excluded from observed totals.", ""])
    for s in r["snapshots"]:
        p = s["payload"]
        source, q = p["source"], p["quality"]
        lines += [f"### {md_text(source['source_title'])}", "", source.get("article_url") or label(r), "",
                  f"{source['project']} · {source['access']} · {source['agent']} · {source['granularity']}",
                  f"Snapshot {s['id']} · SHA-256 {s['content_hash']} · captured {s['created_at']}",
                  f"{q['observed_count']}/{q['expected_count']} days observed · {q['freshness']} at capture.", ""]
        lines.extend("- " + md_text(w["message"]) for w in p["warnings"])
        lines += ["", "| UTC date | Observed pageviews |", "| --- | ---: |"]
        for row in p["observations"]:
            lines.append(f"| {row['date']} | {'Missing' if row['missing'] else row['views']} |")
        lines.append("")
    return "\n".join(lines)


def observations(r, writer):
    writer.writerow(["source_kind", "snapshot_id", "snapshot_hash", "article", "project", "date_utc", "pageviews", "missing"])
    for s in r["snapshots"]:
        source = s["payload"]["source"]
        title = source["source_title"]
        # Keep spreadsheet applications from interpreting an article title as a formula.
        title = "'" + title if title.lstrip().startswith(("=", "+", "-", "@")) else title
        for day in s["payload"]["observations"]:
            writer.writerow([label(r), s["id"], s["content_hash"], title, source["project"], day["date"],
                             day["views"], str(day["missing"]).lower()])


def forecasts(r, writer):
    if "forecasting" not in r["included"]:
        raise AppError(409, "section_not_requested", "This report does not include forecasting.")
    d = r["sections"]["forecasting"]["result"]
    writer.writerow(["source_kind", "snapshot_id", "evaluation", "model", "selected_model", "forward_producer",
                     "inspected_model", "horizon_days", "origin", "target", "lead_day", "prediction", "actual",
                     "actual_minus_prediction", "nominal_80_lower", "nominal_80_upper", "nominal_95_lower",
                     "nominal_95_upper", "interval_reason", "advanced", "method_version", "interval_method"])
    windows = [("forward", d["forward"]), *(("backtest", w) for w in d["backtest"]["windows"])]
    if d["holdout"]:
        windows.append(("holdout", d["holdout"]))
    for kind, window in windows:
        for model, output in window["models"].items():
            for p in output["points"]:
                bands = p.get("bounds") or {}
                writer.writerow([label(r), r["snapshots"][0]["id"], kind, model, d["selection"]["selected_model"],
                                 d["forward"]["primary_model"], r["settings"]["forecast"]["inspected_model"],
                                 d["horizon"], window["origin"], p["date"], p["lead"], p["prediction"],
                                 p.get("actual"), p.get("error"),
                                 *(bands.get(level, {}).get(edge) for level in ("80", "95") for edge in ("lower", "upper")),
                                 p.get("interval_reason"), str(d.get("advanced", False)).lower(),
                                 d.get("method_version"), output.get("interval_method")])


def render(report, fmt):
    if fmt == "json":
        return json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    if fmt == "markdown":
        return markdown(report)
    stream = io.StringIO(newline="")
    (forecasts if fmt == "forecast" else observations)(report, csv.writer(stream))
    return stream.getvalue()

