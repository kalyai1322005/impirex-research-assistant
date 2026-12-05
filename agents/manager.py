from config import ask


def run(state):
    if state["mode"] == "demo":
        return {"tasks": ["Atlas editing time", "Atlas accuracy"]}
    tasks = ask("Plan up to three short keyword queries for reference articles and research literature for the topic. Return {queries: [string]}.", state["topic"]).get("queries", [])
    queries = [q.strip()[:200] for q in tasks if isinstance(q, str) and q.strip()]
    return {"tasks": queries[:3] or [state["topic"]]}
