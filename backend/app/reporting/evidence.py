"""Human-readable evidence shared by the saved page and Markdown renderer."""

def show(number):
    return "unavailable" if number is None else f"{number:,.2f}".rstrip("0").rstrip(".")


def evidence(name, data, request, dates):
    period = f"{dates['start']} to {dates['end']} UTC"
    if name == "similarity":
        q = data["query"]
        scope = data["scope"]
        method = "Z-normalized Euclidean" if data["method"] == "euclidean" else "DTW (±2 days)"
        lines = [
            f"{method} · {q['title']} from {q['start']} to {q['end']} UTC. "
            f"{len(data['matches'])} episodes from {scope['eligible']} eligible windows.",
            f"Query {q['snapshot_id']} captured {q['captured_at']} · SHA-256 {q['content_hash']}.",
            "Retrospective comparison. Captures can postdate the observation period. Lower distances mean closer shapes.",
            "Query daily pageviews · " + ", ".join(map(str, q["values"])),
        ]
        if data["reason"]:
            lines.append(data["reason"])
        for i, m in enumerate(data["matches"], 1):
            follow = ", ".join(d["date"] + " " + ("outside snapshot" if d["outside_snapshot"]
                               else "missing" if d["missing"] else str(d["views"])) for d in m["follow_up"])
            lines.extend([f"{i}. {m['title']} · {m['start']} to {m['end']} UTC · distance {m['distance']:.6g}. "
                          f"Snapshot {m['snapshot_id']} captured {m['captured_at']} · SHA-256 {m['content_hash']}.",
                          "Matched daily pageviews · " + ", ".join(map(str, m["values"])),
                          f"After {m['end']} · {m['available']}/{len(m['follow_up'])} days observed before query · "
                          + (follow or "No days before the query.")])
        return lines
    if name == "news":
        e = data["event"]
        w = e["window"]
        retrieved = data["retrieved_at"] or "No provider request"
        return [f"Spike on {e['peak_date']} ({e['views']:,} observed views). {data['message']}",
                f"Event {e['start']} to {e['end']}. Search “{data['query']}” from {w['start']} to {w['end']} UTC.",
                f"{data['provider']} · {retrieved} · limit {data['limit']} · {data['examined']} examined, "
                f"{data['retained']} retained · {data['outcome']}."]
    if name == "explorer":
        m = data["metrics"]
        lines = [f"{period}: {show(m['total_observed_views'])} observed pageviews across "
                 f"{m['observed_days']} of {m['requested_days']} days."]
        if m["peak_date"]:
            lines.append(f"Observed peak: {m['peak_views']:,} pageviews on {m['peak_date']}.")
        lines.append(f"Mean {show(m['mean_observed_daily_views'])}, median {show(m['median_observed_daily_views'])} "
                     f"and population standard deviation {show(m['daily_variability'])} pageviews per observed day.")
        return lines
    if name == "comparison":
        lines = [f"{period}: totals use {data['compared_days']} of {len(data['dates'])} dates observed for all selected articles."]
        for topic in data["topics"]:
            lines.append(f"{topic['source']['source_title']}: {show(topic['total'])} pageviews on shared dates.")
        mode = request.comparison.mode
        if mode == "share":
            for topic in data["topics"]:
                lines.append(f"{dates['end']} · {topic['source']['source_title']}: "
                             f"{show(topic['share'][-1])}% share of selected articles’ pageviews."
                             if topic['share'][-1] is not None else
                             f"{dates['end']} · Share unavailable: {data['share_reasons'][-1]}")
        if mode == "indexed":
            lines.append(f"Index baseline = 100 over {data['baseline_range']['start']} to {data['baseline_range']['end']}.")
            for topic in data["topics"]:
                lines.append(f"{topic['source']['source_title']} ending index: {show(topic['indexed'][-1])}. "
                             + (topic["baseline_reason"] or ""))
        matrix = data["correlations"][request.comparison.correlation]
        for i, left in enumerate(data["topics"]):
            for j in range(i):
                cell = matrix[i][j]
                lines.append(f"{left['source']['source_title']} / {data['topics'][j]['source']['source_title']}: "
                             f"Pearson r ({request.comparison.correlation}) {show(cell['value'])} on "
                             f"{cell['paired_days']} paired days. {cell['reason'] or ''}")
        return lines
    if name in ("anomalies", "change_points"):
        lines = [f"{period}: {data['eligible_days']} of {data['observed_days']} observed days eligible. "
                 + data["status"].replace("_", " ").capitalize() + "."]
        if name == "anomalies":
            for e in data["events"]:
                lines.append(f"{e['start']} to {e['end']} · {e['direction']}: {e['actual']:,} actual versus "
                             f"{show(e['expected'])} expected pageviews on {e['representative_date']}.")
        else:
            lines.extend(f"{e['date']} · {e['explanation']}" for e in data["findings"])
        return lines
    if name == "lifecycle":
        return [f"{f.get('start') or f.get('peak_date') or period} · {f['label']}. {f['summary']}"
                for f in (data["baseline"], data["spike"], data["seasonality"])]
    if name == "decay":
        e = data["selected"]
        if not e:
            return [f"{period}: no positive spike was detected on eligible dates."]
        cross, fit = data["crossing"], data["fit"]
        observed = (f"First observed halfway crossing on {cross['date']}, day {cross['elapsed_days']} after the peak."
                    if cross["date"] else f"First observed crossing: {cross['reason']}")
        estimate = (f"Fitted half-life: {show(fit['half_life'])} days. Conditional 95% interval "
                    f"{show(fit['lower'])} to {show(fit['upper'])} days." if fit["half_life"] is not None else
                    f"Fitted half-life withheld. {fit['reason']}")
        return [observed, estimate, f"Peak on {e['peak_date']}: {show(e['peak'])} weekly-adjusted pageviews. "
                f"Pre-event median {show(e['reference']['median'])}, halfway threshold {show(cross['threshold'])} views. "
                f"Follow-up ended {e['window_end']} ({e['end_reason']})."]
    selection, forward = data["selection"], data["forward"]
    selected = selection["selected_model"]
    inspected = request.forecast.inspected_model
    inspected = selected if inspected == "auto" else inspected
    lines = [f"{data['horizon']}-day forecast from {forward['origin']}. {selection['reason']}",
             f"Automatic choice: {selected}. Forward producer: {forward['primary_model'] or 'unavailable'}. "
             f"Inspection: {request.forecast.inspected_model}. {forward['reason'] or ''}"]
    if data.get("advanced"):
        lines.append("Advanced comparison enabled. Selection timings include training and prediction across shared folds.")
        for model, costs in data["selection_costs"].items():
            score = data["backtest"]["scores"][model]
            lines.append(f"{model} · MAE {show(score['mae'])} views on {score['origins']} windows. "
                         f"Fit {show(costs['fit_ms'])} ms, prediction {show(costs['prediction_ms'])} ms. "
                         f"{score['reason'] or ''}")
        difference = data["advanced_comparison"]
        if difference["mae_change"] is not None:
            percent = difference["percent_change"]
            lines.append(f"{difference['advanced']} minus {difference['reference']} pooled MAE: "
                         f"{show(difference['mae_change'])} views. "
                         + (f"Change {show(percent)}%." if percent is not None else difference["reason"]))
        else:
            lines.append(difference["reason"])
        if forward["models"][inspected]["reason"]:
            lines.append(forward["models"][inspected]["reason"])
    scored = [("Selection", data["backtest"]["scores"][inspected])]
    if data["holdout"]:
        hold = data["holdout"]
        scored.append((f"Holdout {hold['start']} to {hold['end']}", hold["models"][inspected]["scores"]))
    else:
        lines.append(data["holdout_reason"])
    for label, scores in scored:
        lines.append(f"{label} · {inspected}: MAE {show(scores['mae'])} pageviews over {scores['predictions']} "
                     f"targets. {scores['reason'] or ''}")
        for level, band in scores["intervals"].items():
            lines.append(f"{label} · nominal {level}% interval: observed coverage "
                         f"{band['covered']}/{band['denominator']} issued intervals; mean width {show(band['mean_width'])} views.")
    return lines

