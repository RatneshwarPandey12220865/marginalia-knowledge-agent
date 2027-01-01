"""The agent as a LangGraph graph.

    think -> act -> think ... -> check -> done
      ^                            |
      +----------------------------+  once, when the answer does not cite what it used

`check` is plain code. Every citation has to point at units of a passage that was found in this
run, and an answer that used documents has to cite at least one.
"""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.agent.planner import Planner, PlannerUnavailable
from app.agent.tools import TOOLS, Result, Toolbox
from app.config import get_settings
from app.ingest.passages import units


class State(TypedDict, total=False):
    messages: list[dict]
    calls: list
    answer: list[dict]
    turns: int
    corrected: bool
    objection: str
    model: str
    cost: float


def objection_to(answer: list[dict], toolbox: Toolbox) -> str:
    """Why this answer cannot be used. Empty when it can."""
    if not any(piece["text"].strip() for piece in answer):
        return "The answer is empty."
    cited = [citation for piece in answer for citation in piece["citations"]]
    for citation in cited:
        passage = toolbox.shown.get(citation["passage"])
        if passage is None:
            return "The answer cites a passage that was not found in this search."
        if not 0 <= citation["start"] < citation["end"] <= len(units(passage.blocks)):
            return "The answer cites a part of a passage that does not exist."
    nothing_found = "found nothing" in "".join(piece["text"] for piece in answer)
    if toolbox.shown and not cited and not nothing_found:
        return "The answer has no citation. Cite the passages it is based on."
    return ""


def build_graph(planner: Planner, toolbox: Toolbox, report_step):
    def think(state: State) -> State:
        if state["turns"] >= get_settings().max_turns:
            raise PlannerUnavailable("This took more steps than allowed")
        turn = planner.next(state["messages"], TOOLS)
        return {
            "messages": [*state["messages"], {"role": "assistant", "content": turn.content}],
            "calls": turn.calls,
            "answer": turn.answer,
            "turns": state["turns"] + 1,
            "model": turn.model,
            "cost": state["cost"] + turn.cost_usd,
        }

    def act(state: State) -> State:
        results = []
        for call in state["calls"]:
            result: Result = toolbox.run(call.name, call.arguments)
            report_step(call.name, result)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": result.content,
                    "is_error": result.failed,
                }
            )
        return {"messages": [*state["messages"], {"role": "user", "content": results}]}

    def check(state: State) -> State:
        objection = objection_to(state["answer"], toolbox)
        if not objection:
            return {"objection": ""}
        if state["corrected"]:
            raise PlannerUnavailable("The answer could not be backed by the documents")
        again = f"{objection} Please write the answer again."
        return {
            "objection": objection,
            "corrected": True,
            "messages": [*state["messages"], {"role": "user", "content": again}],
        }

    graph = StateGraph(State)
    graph.add_node("think", think)
    graph.add_node("act", act)
    graph.add_node("check", check)
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", lambda s: "act" if s["calls"] else "check")
    graph.add_edge("act", "think")
    graph.add_conditional_edges("check", lambda s: "think" if s["objection"] else END)
    return graph.compile()


def run(question: str, planner: Planner, toolbox: Toolbox, report_step) -> State:
    return build_graph(planner, toolbox, report_step).invoke(
        {
            "messages": [{"role": "user", "content": question}],
            "turns": 0,
            "corrected": False,
            "cost": 0.0,
        },
        {"recursion_limit": 3 * get_settings().max_turns},
    )
