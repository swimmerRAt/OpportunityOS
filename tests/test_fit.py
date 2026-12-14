import pytest
from langchain_core.messages import AIMessage
from opportunity_os.fit import make_assessor
from opportunity_os.selection import Opportunity, Profile
from test_agent import InspectableModel

PROFILE = Profile.model_validate({"id": "test", "synthetic": True, "goals": ["AI"]})
OPPORTUNITY = Opportunity.model_validate({"id": "x", "version": 1, "synthetic": True, "title": "AI demo"})


def test_assessor_uses_context_tool_and_validates_output():
    model = InspectableModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "get_screening_context", "args": {}, "id": "read"}]),
        AIMessage(content='{"fit":"MATCH","reason":"AI goal"}'),
    ])
    assert make_assessor(model, provider="fake")(PROFILE, OPPORTUNITY) == ("MATCH", "AI goal")
    assert all(names == ["get_screening_context"] for names in model.bound_names)


def test_assessor_rejects_answer_without_tool_call():
    model = InspectableModel(responses=[AIMessage(content='{"fit":"MATCH","reason":"AI goal"}')])
    with pytest.raises(ValueError, match="did not call"):
        make_assessor(model, provider="fake")(PROFILE, OPPORTUNITY)


def test_assessor_rejects_unstructured_response():
    model = InspectableModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "get_screening_context", "args": {}, "id": "read"}]),
        AIMessage(content="MATCH <tool_call>"),
    ])
    with pytest.raises(ValueError, match="valid assessment JSON"):
        make_assessor(model, provider="fake")(PROFILE, OPPORTUNITY)
