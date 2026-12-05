from typing import TypedDict
from langgraph.graph import START, END, StateGraph
from agents import manager, researcher, source_finder, fact_checker, analyst, report_generator
from config import DEMO
from rag.quick import silver_question, silver_report, quick_report


class State(TypedDict, total=False):
    topic: str
    mode: str
    tasks: list
    hits: list
    warnings: list
    sources: list
    findings: list
    analysis: str
    comparisons: list
    kind: str
    coverage: str
    conclusion: str


builder = StateGraph(State)
previous = START
for name, module in [("Manager", manager), ("Research", researcher), ("Sources", source_finder),
                     ("Fact checker", fact_checker), ("Analysis", analyst), ("Report", report_generator)]:
    builder.add_node(name, module.run)
    builder.add_edge(previous, name)
    previous = name
builder.add_edge(previous, END)
graph = builder.compile()


def research(topic, mode, on_step=None):
    if mode not in ("demo", "live") or not topic.strip() or len(topic) > 500:
        raise ValueError("Choose demo or live and enter a topic of 1–500 characters.")
    topic = topic.strip()
    if silver_question(topic):
        return silver_report(topic)
    if mode == "demo" and topic.casefold() != DEMO.casefold():
        return quick_report(topic)
    state = {"topic": topic, "mode": mode}
    for event in graph.stream(state, stream_mode="updates"):
        for name, updates in event.items():
            state.update(updates)
            if on_step:
                on_step(name)
    state.pop("hits", None)
    return state
