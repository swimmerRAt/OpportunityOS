from typing import Any

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage

from opportunity_os.agent import create_demo_agent


class InspectableModel(FakeMessagesListChatModel):
    bound_names: list[list[str]] = []

    def bind_tools(self, tools: Any, **kwargs: Any):
        self.bound_names.append([getattr(t, "name", "") for t in tools])
        return self


def test_deep_agent_calls_tool_and_only_exposes_context():
    model = InspectableModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "get_demo_context", "args": {}, "id": "call-1"}]),
        AIMessage(content="A synthetic draft."),
    ])
    calls = []
    agent = create_demo_agent(model, provider="fake", calls=calls)
    result = agent.invoke({"messages": [{"role": "user", "content": "Read context."}]})
    assert calls == ["get_demo_context"]
    assert all(names == ["get_demo_context"] for names in model.bound_names)
    assert any(isinstance(message, ToolMessage) and 'demo-vision' in message.content for message in result["messages"])


def test_hallucinated_filesystem_call_cannot_write():
    model = InspectableModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "write_file", "args": {"file_path": "/forbidden", "content": "bad"}, "id": "call-bad"}]),
        AIMessage(content="done"),
    ])
    result = create_demo_agent(model, provider="fake").invoke({"messages": [{"role": "user", "content": "Try writing."}]})
    errors = [m for m in result["messages"] if isinstance(m, ToolMessage) and m.tool_call_id == "call-bad"]
    assert len(errors) == 1 and errors[0].status == "error"
    assert "/forbidden" not in result.get("files", {})
