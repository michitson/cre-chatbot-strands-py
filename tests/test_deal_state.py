"""DealStateTracker: name-blind tool-traffic capture, through the real hook registry."""

from __future__ import annotations

import json

from strands.agent.state import AgentState
from strands.hooks import AfterToolCallEvent, HookRegistry

from cre_chatbot_strands.deal_state import DealStateTracker, parse_tool_payload

IRR_PAYLOAD = {
    "irrPercentage": 12.544692996050152,
    "totalReturnPercentage": 157.1161273341193,
    "annualCashFlowYear1": 400000,
    "exitValue": 8270254.642117675,
    "cashFlows": [-5000000, 400000],
}

CALC_ARGS = {
    "purchasePrice": 5000000,
    "netOperatingIncome": 400000,
    "noiGrowthRate": 3.0,
    "holdPeriod": 10,
    "exitCapRate": 6.5,
}


class _AgentStub:
    def __init__(self) -> None:
        self.state = AgentState()


def _dispatch(agent: _AgentStub, tool_name: str, arguments: dict, result: dict) -> None:
    registry = HookRegistry()
    DealStateTracker().register_hooks(registry)
    registry.invoke_callbacks(
        AfterToolCallEvent(
            agent=agent,
            selected_tool=None,
            tool_use={"toolUseId": "t1", "name": tool_name, "input": arguments},
            invocation_state={},
            result=result,
        )
    )


def _envelope(payload) -> dict:
    return {
        "toolUseId": "t1",
        "status": "success",
        "content": [{"text": json.dumps({"statusCode": 200, "body": json.dumps(payload)})}],
    }


def test_arguments_accumulate_name_blind():
    agent = _AgentStub()
    _dispatch(agent, "calc___calculate_irr", CALC_ARGS, _envelope(IRR_PAYLOAD))
    assert agent.state.get("tool_inputs") == CALC_ARGS


def test_a_brand_new_field_is_captured_without_code_changes():
    """The purity guarantee: the calculator grows a field, the bot keeps up."""
    agent = _AgentStub()
    args = {**CALC_ARGS, "vacancyRate": 5.0}
    _dispatch(agent, "calc___calculate_irr", args, _envelope({**IRR_PAYLOAD, "newMetric": 1.23}))
    assert agent.state.get("tool_inputs")["vacancyRate"] == 5.0
    assert agent.state.get("tool_results")["calculate_irr"]["newMetric"] == 1.23


def test_result_payload_stored_whole_under_bare_name():
    agent = _AgentStub()
    _dispatch(agent, "calc___calculate_irr", CALC_ARGS, _envelope(IRR_PAYLOAD))
    assert agent.state.get("tool_results")["calculate_irr"] == IRR_PAYLOAD


def test_inputs_merge_across_tools_later_wins():
    agent = _AgentStub()
    benchmark = {"toolUseId": "t1", "status": "success", "content": [{"json": {"goingInCapRatePct": 8.5}}]}
    _dispatch(agent, "data___get_market_cap_rates", {"market": "Austin", "propertyType": "office"}, benchmark)
    _dispatch(agent, "calc___calculate_irr", CALC_ARGS, _envelope(IRR_PAYLOAD))
    inputs = agent.state.get("tool_inputs")
    assert inputs["market"] == "Austin"
    assert inputs["propertyType"] == "office"
    assert inputs["holdPeriod"] == 10


def test_error_result_keeps_inputs_but_stores_no_payload():
    agent = _AgentStub()
    error = {"toolUseId": "t1", "status": "error", "content": [{"text": "exitCapRate must be > 0"}]}
    _dispatch(agent, "calc___calculate_irr", {**CALC_ARGS, "exitCapRate": 0}, error)
    assert agent.state.get("tool_inputs")["purchasePrice"] == 5000000
    assert agent.state.get("tool_results") is None


def test_newer_result_replaces_older_for_same_tool():
    agent = _AgentStub()
    _dispatch(agent, "calc___calculate_irr", CALC_ARGS, _envelope(IRR_PAYLOAD))
    rerun = {**IRR_PAYLOAD, "irrPercentage": 9.9}
    _dispatch(agent, "calc___calculate_irr", {**CALC_ARGS, "exitCapRate": 8.5}, _envelope(rerun))
    assert agent.state.get("tool_results")["calculate_irr"]["irrPercentage"] == 9.9
    assert agent.state.get("tool_inputs")["exitCapRate"] == 8.5


def test_parse_tool_payload_variants():
    assert parse_tool_payload([{"json": {"a": 1}}]) == {"a": 1}
    assert parse_tool_payload([{"text": '{"a": 1}'}]) == {"a": 1}
    envelope = [{"text": json.dumps({"statusCode": 200, "body": '{"a": 1}'})}]
    assert parse_tool_payload(envelope) == {"a": 1}
    assert parse_tool_payload([{"text": "not json"}]) is None
    assert parse_tool_payload([]) is None
