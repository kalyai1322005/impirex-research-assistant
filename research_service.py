from database.policy import acting_as
from workflow.graph import research
from rag.retriever import answer


def run_for(owner, question, mode, on_step=None):
    with acting_as(owner):
        return research(question, mode, on_step)


def answer_for(owner, report, question):
    with acting_as(owner):
        return answer(report, question)
