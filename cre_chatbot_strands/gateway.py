"""MCP clients for the AgentCore Gateways (AWS_IAM inbound auth).

Each Gateway exposes an MCP streamable-HTTP endpoint whose requests must be
SigV4-signed (service ``bedrock-agentcore``). ``mcp-proxy-for-aws`` provides the
signed transport; Strands' ``MCPClient`` runs the MCP session on a background
thread and is designed to stay open across many tool calls — so the server
starts both clients once (FastAPI lifespan) and reuses them for every request.

Caveat: a single MCP session is not documented as safe under concurrent
in-flight tool calls. Fine for a local demo server; pool clients before putting
this behind real traffic.
"""

from __future__ import annotations

from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client
from strands.tools.mcp import MCPClient

from cre_chatbot_strands import config


def make_gateway_client(endpoint: str, region: str | None = None) -> MCPClient:
    """An MCPClient whose transport SigV4-signs every request with ambient AWS creds."""
    return MCPClient(
        lambda: aws_iam_streamablehttp_client(
            endpoint=endpoint,
            aws_service="bedrock-agentcore",
            aws_region=region or config.AWS_REGION,
        )
    )


class GatewayToolbox:
    """The two dev Gateways (calc + data) as one startable/stoppable tool source.

    Gateway prefixes each tool with its target name: ``calc___calculate_irr``,
    ``data___get_market_cap_rates``, etc.
    """

    def __init__(self, calc_url: str | None = None, data_url: str | None = None):
        self._clients = [
            make_gateway_client(calc_url or config.GATEWAY_CALC_URL),
            make_gateway_client(data_url or config.GATEWAY_DATA_URL),
        ]
        self.tools: list = []

    def start(self) -> None:
        for client in self._clients:
            client.start()
            self.tools.extend(client.list_tools_sync())

    def stop(self) -> None:
        for client in self._clients:
            try:
                client.stop(None, None, None)
            except Exception:  # noqa: BLE001 - best-effort shutdown
                pass
        self.tools = []

    @property
    def tool_names(self) -> list[str]:
        return [t.tool_name for t in self.tools]
