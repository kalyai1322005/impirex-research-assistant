from rag.document_loader import FIXTURES, search, search_encyclopedia


def run(state):
    if state["mode"] == "demo":
        return {"hits": [dict(title=t, abstract=a, url="", author="Demo fixture", year="—", journal="Fictional", type=[]) for t, a in FIXTURES]}
    hits = []
    warnings = []
    for task in state["tasks"]:
        for name, provider in (("Europe PMC", search), ("Wikipedia", search_encyclopedia)):
            try:
                hits.extend(provider(task))
            except (OSError, ValueError, KeyError) as exc:
                warnings.append(f"{name} failed for {task}: {type(exc).__name__}")
    if not hits or not any(term in state["topic"].lower() for term in ("health", "medic", "clinical", "patient")):
        from rag.quick import web_sources
        try:
            for row in web_sources(state["topic"]):
                hits.append(dict(row, journal=row["author"], type=["search excerpt"]))
        except Exception:
            warnings.append("Web search was unavailable.")
    if warnings and not hits:
        raise RuntimeError("No sources retrieved. " + " | ".join(warnings))
    return {"hits": hits, "warnings": warnings}
