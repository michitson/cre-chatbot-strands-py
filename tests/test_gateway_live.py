"""Live integration tests against the REAL AgentCore Gateway (env-gated).

This repo carries no IRR math — the calculation runs behind the calc Gateway —
so correctness is verified over the network: each case in a golden fixture of
IRR reference values (inputs plus expected outputs, precomputed to full float
precision) is sent through the live ``calculate_irr`` tool and must match
exactly. The fixture file lives in a sibling checkout (``FIXTURE_PATH`` below);
when that directory is absent the tests skip rather than fail.

Run with: ``RUN_LIVE=1 uv run pytest tests/test_gateway_live.py``
Needs AWS credentials with ``bedrock-agentcore:InvokeGateway``. Skipped otherwise.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

RUN_LIVE = os.getenv("RUN_LIVE") == "1"

FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "cre-chatbot-amplify" / "irr_reference_values.json"
)

pytestmark = [
    pytest.mark.skipif(not RUN_LIVE, reason="live gateway test; set RUN_LIVE=1"),
    pytest.mark.skipif(not FIXTURE_PATH.exists(), reason="IRR reference fixture not present (see FIXTURE_PATH)"),
]

# The fixture file records inputs in snake_case; the Gateway tools' schemas
# use camelCase argument names.
_INPUT_KEY_CAMEL = {
    "purchase_price": "purchasePrice",
    "net_operating_income": "netOperatingIncome",
    "noi_growth_rate": "noiGrowthRate",
    "hold_period": "holdPeriod",
    "exit_cap_rate": "exitCapRate",
}


def _camel_inputs(inputs: dict) -> dict:
    return {_INPUT_KEY_CAMEL[k]: v for k, v in inputs.items()}


@pytest.fixture(scope="module")
def calc_client():
    from cre_chatbot_strands.gateway import make_gateway_client
    from cre_chatbot_strands import config

    client = make_gateway_client(config.GATEWAY_CALC_URL)
    with client:
        yield client


def _fixture_cases():
    if not FIXTURE_PATH.exists():
        return []
    return json.loads(FIXTURE_PATH.read_text())


@pytest.mark.parametrize("case", _fixture_cases(), ids=lambda c: c["name"])
def test_golden_fixture_through_live_gateway(calc_client, case):
    from cre_chatbot_strands.deal_state import parse_tool_payload

    result = calc_client.call_tool_sync(
        tool_use_id=f"golden-{case['name']}",
        name="calc___calculate_irr",
        arguments=_camel_inputs(case["inputs"]),
    )
    assert result["status"] == "success", result
    payload = parse_tool_payload(result["content"])
    assert payload is not None, result
    assert payload["irrPercentage"] == pytest.approx(case["irr_pct"], abs=1e-9)
    assert payload["exitValue"] == pytest.approx(case["exit_value"], abs=1e-6)


def test_both_gateways_list_the_four_tools():
    from cre_chatbot_strands.gateway import GatewayToolbox

    toolbox = GatewayToolbox()
    toolbox.start()
    try:
        names = set(toolbox.tool_names)
    finally:
        toolbox.stop()
    assert {
        "calc___calculate_irr",
        "calc___run_sensitivity",
        "data___get_market_cap_rates",
        "data___get_comparable_sales",
    } <= names
