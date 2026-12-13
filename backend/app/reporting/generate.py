"""Generate the report once. Everything needed by renderers is copied here."""
from app.analytics import anomalies, change_points, comparison, decay, explorer, forecasting, lifecycle
from app.reporting.evidence import evidence
from app.reporting.reuse import VERSIONS, fingerprint, options_for

FORMAT = "crowdpulse-report-v1"
ORDER = ("explorer", "anomalies", "change_points", "lifecycle", "decay", "forecasting", "comparison")


def summary_for(request, snapshots):
    articles = [s["payload"]["source"]["source_title"] for s in snapshots]
    return {"title": request.title or " / ".join(articles), "articles": articles,
            "type": "comparison" if request.comparison else "single", "included": request.included,
            "requested_range": snapshots[0]["payload"]["requested_range"]}


def generate(request, snapshots, created_at, reuse=None, progress=lambda name: None, demo=False):
    identities = [(s["id"], s["content_hash"]) for s in snapshots]
    if [str(i) for i in request.snapshot_ids] != [str(i) for i, _ in identities]:
        raise explorer.AnalyticsError("snapshot_mismatch", "The requested snapshots are unavailable.")
    for s in snapshots:
        if any(s[key] != s["payload"].get(key) for key in ("policy_version", "content_hash")):
            raise explorer.invalid()
    info = summary_for(request, snapshots)
    payload = snapshots[0]["payload"]
    sections = {name: {"status": "not_requested"} for name in ORDER}
    findings = []
    adjusted = None
    changes = None

    def weekly():
        nonlocal adjusted
        if adjusted is None:
            adjusted = lifecycle.adjusted_event_analysis(payload)
        return adjusted

    for name in ORDER:
        if name not in request.included:
            continue
        progress(name)
        opts = options_for(name, request)
        key = fingerprint(name, identities, opts)
        data = (reuse or {}).get(key)
        if data is None:
            if name == "explorer":
                data = explorer.describe_dataset(payload)
            elif name == "comparison":
                data = comparison.compare_snapshots(snapshots)
            elif name == "forecasting":
                data = forecasting.analyze_forecasting(payload, **opts)
            elif name == "anomalies":
                data = anomalies.analyze_anomalies(payload)
            elif name == "change_points":
                signal = {r["date"]: r["adjusted"] for r in weekly()["days"]} if adjusted else None
                data = change_points.analyze_change_points(payload, adjusted=signal)
            elif name == "lifecycle":
                last = weekly()["days"][-1]["date"]
                end_run = next((r for r in adjusted["runs"] if r["end"] == last), None)
                relevant = ([c for c in changes if c["date"] >= end_run["start"]]
                            if changes is not None and end_run else None)
                data = lifecycle.analyze_lifecycle(payload, weekly(), relevant)
            elif name == "decay":
                data = {**decay.analyze_event_window(weekly(), **opts),
                        "warnings": payload["warnings"], "quality": payload["quality"]}
        if name == "anomalies" and any(n in request.included for n in ("change_points", "decay", "lifecycle")):
            # Lifecycle's run fitter annotates rows. Keep the frozen anomaly output independent.
            adjusted = lifecycle.adjusted_event_analysis(payload, {**data, "days": [r.copy() for r in data["days"]]})
        if name == "change_points":
            changes = data["findings"]
        lines = evidence(name, data, request, info["requested_range"])
        unavailable = (data.get("status") == "insufficient_history"
                       or (name == "explorer" and not data["metrics"]["observed_days"])
                       or (name == "decay" and (not data["fit"] or data["fit"]["half_life"] is None))
                       or (name == "lifecycle" and data["baseline"]["label"] == "Insufficient history")
                       or (name == "forecasting" and data["forward"]["primary_model"] is None)
                       or (name == "comparison" and not data["compared_days"]))
        sections[name] = {"status": "limited" if unavailable else "available", "method_version": VERSIONS[name],
                          "evidence": lines, "result": data}
        findings.append({"section": name, "text": " ".join(lines[:2]) if name == "decay" else lines[0]})
    settings = request.model_dump(mode="json", exclude={"action_id"})
    if request.similarity_id:
        progress("similarity")
        saved = (reuse or {}).get("similarity")
        if (not saved or saved["id"] != str(request.similarity_id)
                or saved["query"]["snapshot_id"] != identities[0][0]
                or saved["query"]["content_hash"] != identities[0][1]):
            raise explorer.AnalyticsError("invalid_similarity", "The selected comparison is unavailable.")
        lines = evidence("similarity", saved, request, info["requested_range"])
        sections["similarity"] = {"status": "available" if saved["matches"] else "limited",
                                  "method_version": saved["method_version"], "result": saved, "evidence": lines}
        findings.append({"section": "similarity", "text": lines[0]})
    else:
        settings.pop("similarity_id")
    if request.investigation_id:
        progress("news")
        news = (reuse or {}).get("news")
        if (not news or news["id"] != str(request.investigation_id)
                or news["snapshot_id"] != identities[0][0] or news["content_hash"] != identities[0][1]):
            raise explorer.AnalyticsError("invalid_investigation", "The selected investigation is unavailable.")
        lines = evidence("news", news, request, info["requested_range"])
        sections["news"] = {"status": "available" if news["outcome"] in {"matches", "empty"} else "limited",
                            "method_version": news["method_version"], "evidence": lines, "result": news}
        findings.append({"section": "news", "text": lines[0]})
    else:
        settings.pop("investigation_id")
    return {**info, "id": str(request.action_id), "created_at": created_at, "format_version": FORMAT,
            "synthetic_demo": demo, "settings": settings,
            "snapshots": snapshots, "findings": findings, "sections": sections}

