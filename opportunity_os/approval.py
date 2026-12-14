"""In-memory interrupt/resume demonstration; this never writes a confirmed plan."""
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


class ApprovalState(TypedDict, total=False):
    draft: str
    result: str


def review(state: ApprovalState):
    answer = interrupt({"draft": state["draft"], "question": "Approve this demonstration draft?"})
    if answer is True:
        return {"result": "approved_demo_only"}
    return {"result": "rejected_demo_only"}


def build_approval_graph():
    graph = StateGraph(ApprovalState)
    graph.add_node("review", review)
    graph.add_edge(START, "review")
    graph.add_edge("review", END)
    return graph.compile(checkpointer=InMemorySaver())


def run_interactive(draft):
    graph = build_approval_graph()
    config = {"configurable": {"thread_id": "approval-demo"}}
    paused = graph.invoke({"draft": draft}, config)
    print("Paused:", paused["__interrupt__"][0].value)
    answer = input("Approve demo? [y/N] ").strip().lower() == "y"
    print("Resumed:", graph.invoke(Command(resume=answer), config)["result"])


def main():
    run_interactive("Synthetic demo draft: prepare a short AI vision demo.")


if __name__ == "__main__":
    main()
