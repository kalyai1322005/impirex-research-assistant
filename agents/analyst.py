from collections import Counter


def run(state):
    findings = state["findings"]
    counts = Counter(f["status"] for f in findings)
    summary = ", ".join(f"{n} {label}" for label, n in counts.items()) or "No assessable claims"
    comparisons = []
    for f in findings:
        sides = {s: sorted({e["source"] for e in f["evidence"] if e["stance"] == s}) for s in ("supports", "disputes")}
        comparisons.append(f["claim"] + " Support: " + (", ".join(sides["supports"]) or "none found") + ". Counterevidence: " + (", ".join(sides["disputes"]) or "none found") + ".")
    return {"analysis": summary + ".", "comparisons": comparisons}
