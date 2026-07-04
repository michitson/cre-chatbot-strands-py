"""MCP clients for the AgentCore Gateways this service gets its tools from.

Background for newcomers: an **Amazon Bedrock AgentCore Gateway** is a managed
MCP (Model Context Protocol) server — you register backends (here: Lambda
functions) as *targets* with JSON tool schemas, and the Gateway publishes them
as callable tools at an HTTPS ``/mcp`` endpoint. This service therefore
contains no tool implementations at all: the agent discovers the tools, their
schemas, and their descriptions from the Gateways at startup (MCP
``list_tools``) and invokes them over the network.

Two Gateway specifics matter in this file:

- **Auth**: the Gateways use the ``AWS_IAM`` inbound authorizer, so every HTTP
  request must be SigV4-signed for service ``bedrock-agentcore``. The signed
  transport comes from ``mcp-proxy-for-aws`` (an official AWS helper);
  credentials resolve from the standard AWS chain (env, profile, role). The
  caller needs the ``bedrock-agentcore:InvokeGateway`` IAM permission.
- **Namespacing**: a Gateway prefixes each tool with its target name, e.g.
  target ``calc`` exposes ``calc___calculate_irr``.

Lifetime: Strands' ``MCPClient`` runs its MCP session on a background thread
and is designed to stay open across many tool calls, so the server starts both
clients once (FastAPI lifespan) and reuses them for every request. Caveat: a
single MCP session is not documented as safe under concurrent in-flight tool
calls — fine for a local demo server; pool clients before real traffic.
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
    """Both Gateways (calculation + market data) as one startable tool source.

    ``start()`` opens both MCP sessions and fetches the combined tool list;
    ``tools`` is what gets handed to every Agent. Tool names arrive
    Gateway-prefixed (see module docstring).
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
