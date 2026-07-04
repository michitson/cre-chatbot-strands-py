"""wire.py — the single contract adapter: generic agent.state → UI field names."""

from __future__ import annotations

from strands.agent.state import AgentState

from cre_chatbot_strands.wire import state_to_response


def _state(**items) -> AgentState:
    state = AgentState()
    for key, value in items.items():
        state.set(key, value)
    return state


def test_response_has_exactly_the_contract_keys():
    payload = state_to_response(_state(), "hello", "s1").model_dump()
    assert set(payload) == {"response", "sessionId", "propertyType", "collectedFields", "irrResult"}


def test_empty_state_maps_to_nulls_and_empty_dict():
    payload = state_to_response(_state(), "hi", "s1").model_dump()
    assert payload["propertyType"] is None
    assert payload["collectedFields"] == {}
    assert payload["irrResult"] is None


def test_irr_result_is_the_calculate_irr_payload_passed_through():
    result = {"irrPercentage": 12.5, "exitValue": 8270254.0, "someFutureMetric": 42}
    payload = state_to_response(
        _state(tool_results={"calculate_irr": result}), "done", "s2"
    ).model_dump()
    assert payload["irrResult"] == result  # whole payload, unknown fields included


def test_property_type_and_fields_come_from_tool_inputs():
    inputs = {"propertyType": "office", "market": "Austin", "purchasePrice": 5000000}
    payload = state_to_response(_state(tool_inputs=inputs), "ok", "s3").model_dump()
    assert payload["propertyType"] == "office"
    assert payload["collectedFields"] == inputs  # keys exactly as the schemas name them


def test_other_tools_results_do_not_leak_into_irr_result():
    payload = state_to_response(
        _state(tool_results={"get_market_cap_rates": {"goingInCapRatePct": 8.5}}), "ok", "s4"
    ).model_dump()
    assert payload["irrResult"] is None
