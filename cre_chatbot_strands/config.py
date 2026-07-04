"""Environment configuration with working defaults.

The defaults point at the dev Gateways deployed 2026-07-03 from
``../agentcore-deal-analyst`` (account 571029153751, us-west-2). Override via env
or ``.env`` (see ``.env.example``).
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
