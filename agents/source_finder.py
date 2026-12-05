def run(state):
    sources = []
    seen = set()
    for hit in state["hits"]:
        key = hit["url"] or hit["title"]
        if key in seen:
            continue
        seen.add(key)
        types = ", ".join(hit["type"]).lower()
        if "retract" in types or hit["title"].lower().startswith("retracted"):
            continue
        signals = [f"Publication type: {types or 'unclassified'}", f"Venue: {hit['journal']}"]
        if "preprint" in types or "/PPR/" in hit["url"]:
            signals.append("Preprint: peer review unconfirmed")
        sources.append(dict(hit, id=f"S{len(sources)+1}", signals=signals))
    return {"sources": sources}
