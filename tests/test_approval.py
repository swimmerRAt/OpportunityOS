import pytest
from langgraph.types import Command
from opportunity_os.approval import build_approval_graph


@pytest.mark.parametrize("answer,expected", [(True, "approved_demo_only"), (False, "rejected_demo_only"), ("yes", "rejected_demo_only")])
def test_interrupt_and_resume(answer, expected):
    graph = build_approval_graph()
    config = {"configurable": {"thread_id": "test"}}
    paused = graph.invoke({"draft": "synthetic"}, config)
    assert paused["__interrupt__"][0].value["draft"] == "synthetic"
    assert "result" not in paused
    resumed = graph.invoke(Command(resume=answer), config)
    assert resumed["result"] == expected
    assert resumed["draft"] == "synthetic"
