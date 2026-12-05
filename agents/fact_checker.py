from config import ask, rate_limit_message
from rag.passages import select_passages
from rag.document_loader import FIXTURES


def verdict(claim, items, sources):
    lookup = {s["id"]: s["abstract"] for s in sources}
    evidence = []
    for item in items:
        if not isinstance(item, dict):
            continue
        sid, quote, stance = (item.get(k) for k in ("source", "quote", "stance"))
        if isinstance(sid,str) and sid in lookup and isinstance(quote, str) and len(quote.strip().split()) >= 3 and quote in lookup[sid] and stance in ("supports", "disputes"):
            evidence.append(dict(source=sid, quote=quote, stance=stance))
    stances = {e["stance"] for e in evidence}
    status = "unsupported"
    if "disputes" in stances:
        status = "conflicting evidence" if "supports" in stances else "contradicted"
    elif "supports" in stances:
        status = "supported by retrieved evidence"
    return dict(claim=claim, status=status, evidence=evidence)


def check_claim(claim, passages):
    return ask("Check this claim against ALL supplied abstracts. Look for counterevidence. Match population, comparator and strength of conclusion. Return {evidence:[{source,quote,stance}]} with exact substantive quotations and stance supports or disputes. Omit irrelevant or inconclusive passages.", [claim, passages]).get("evidence", [])


def run(state):
    sources = state["sources"]
    if state["mode"] == "demo":
        claims = ["The Atlas pilot included 40 editors.", "Atlas reduced editing time.", "Atlas improved accuracy."]
        judgments = [[dict(source="S1", quote=claims[0], stance="supports")],
                     [dict(source="S1", quote=FIXTURES[0][1].split(". ")[1], stance="supports"),
                      dict(source="S2", quote=FIXTURES[1][1], stance="disputes")], []]
    elif sources:
        docs = select_passages(state["topic"], sources, count=4, width=900)
        if not docs:
            return {"findings": [], "coverage": "Only search listings or empty sources were retrieved. No claims were assessed."}
        findings = []
        try:
            response = ask("Draft up to three atomic claims relevant to the topic. Preserve population, outcome and uncertainty. Return {claims:[string]}.", [state["topic"], docs])
            claims = [c for c in response.get("claims", []) if isinstance(c, str) and c.strip()][:3]
            for claim in claims:
                passages = select_passages(claim, sources, count=4, width=900)
                items = check_claim(claim, passages)
                findings.append(verdict(claim, items if isinstance(items, list) else [], passages))
        except Exception as exc:
            if getattr(exc, "status_code", None) != 429:
                raise
            warning = "Fact checking stopped before completion. " + rate_limit_message(exc)
            return {"findings": findings, "kind": "partial", "warnings": [*state.get("warnings", []), warning],
                    "coverage": f"{len(sources)} sources retained; {len(findings)} claims fully assessed before interruption."}
        return {"findings": findings, "coverage": f"{len(sources)} sources collected. Up to four relevant passages per claim were reviewed. Search listings alone are excluded."}
    else:
        claims, judgments = [], []
    findings = []
    for claim, items in zip(claims, judgments):
        passages = sources
        findings.append(verdict(claim, items if isinstance(items,list) else [], passages))
    return {"findings": findings, "coverage": f"{len(sources)} sources collected. Each live claim is assessed against up to ten relevant passages. Search listings alone are excluded."}
