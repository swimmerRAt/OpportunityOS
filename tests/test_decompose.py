import pytest
from langchain_core.messages import AIMessage
from opportunity_os.decompose import decompose
from opportunity_os.selection import Opportunity, Profile
from test_agent import InspectableModel


def test_decompose_calls_readonly_tool_and_validates_requirement_links():
    profile = Profile.model_validate({"id": "p", "synthetic": True, "goals": ["AI"]})
    opportunity = Opportunity.model_validate({"id": "o", "version": 1, "synthetic": True,
                                               "title": "AI", "requirements": ["demo"]})
    raw = '{"tasks":[{"id":"t","title":"Build demo","minutes":60,"mandatory":true,"depends_on":[],"requirement_indices":[0]}]}'
    model = InspectableModel(responses=[AIMessage(content="", tool_calls=[{"name": "get_task_context", "args": {}, "id": "read"}]), AIMessage(content=raw)])
    assert decompose(model, profile, opportunity, provider="fake")["tasks"][0]["id"] == "t"
    assert all(names == ["get_task_context"] for names in model.bound_names)
    missing = InspectableModel(responses=[AIMessage(content=raw)])
    with pytest.raises(ValueError, match="did not call"):
        decompose(missing, profile, opportunity, provider="fake")
