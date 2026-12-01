# review/graph.py  (synthetic sample code)
from typing import Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from review.nodes import classify_clauses, draft_redlines, playbook_lookup, split_clauses


class ReviewState(TypedDict, total=False):
    contract_text: str
    clauses: list[dict]
    redlines: list[dict]
    decisions: dict[str, Literal["approve", "edit", "reject"]]


def lawyer_review(state: ReviewState) -> ReviewState:
    # pauses the graph; resumed with the lawyer's decisions from the review UI
    decisions = interrupt({"redlines": state["redlines"]})
    return {"decisions": decisions}


def build_graph(db_url: str):
    g = StateGraph(ReviewState)
    g.add_node("split", split_clauses)
    g.add_node("classify", classify_clauses)
    g.add_node("playbook", playbook_lookup)
    g.add_node("draft", draft_redlines)
    g.add_node("review", lawyer_review)
    g.set_entry_point("split")
    g.add_edge("split", "classify")
    g.add_edge("classify", "playbook")
    g.add_edge("playbook", "draft")
    g.add_edge("draft", "review")
    g.add_edge("review", END)
    return g.compile(checkpointer=PostgresSaver.from_conn_string(db_url))
