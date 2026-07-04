"""Environment configuration with working defaults.

Every setting can be overridden via environment variables or a ``.env`` file
(see ``.env.example``). The Gateway defaults point at the **author's** live
development deployment in ``us-west-2`` — those Gateways use the ``AWS_IAM``
authorizer, so they only answer callers from the same AWS account; anyone else
gets a 403. To run this yourself: deploy your own two Gateways (any
MCP-published tools whose schemas match the roles described in
``system_prompt.md`` will do) and point these two URLs at them.

- ``GATEWAY_CALC_URL`` / ``GATEWAY_DATA_URL`` — the MCP endpoints of the two
  Amazon Bedrock AgentCore Gateways this service consumes its tools from
  (calculation tools and market-data tools respectively).
- ``AWS_REGION`` — used both for SigV4-signing Gateway requests and for the
  Bedrock model calls.
- ``MODEL_ID`` — the Bedrock model the agent runs on.
- ``SESSIONS_DIR`` — where conversation sessions persist (one subdirectory per
  session id).
"""

from __future__ import annotations

import os

GATEWAY_CALC_URL = os.getenv(
    "GATEWAY_CALC_URL",
    "https://dealanalyst-calc-ukpswppwx0.gateway.bedrock-agentcore.us-west-2.amazonaws.com/mcp",
)
GATEWAY_DATA_URL = os.getenv(
    "GATEWAY_DATA_URL",
    "https://dealanalyst-data-3nnnbhg09h.gateway.bedrock-agentcore.us-west-2.amazonaws.com/mcp",
)
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
MODEL_ID = os.getenv("MODEL_ID", "global.anthropic.claude-sonnet-4-6")
SESSIONS_DIR = os.getenv("SESSIONS_DIR", "./sessions")
