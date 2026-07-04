"""Generic tool-traffic tracking via Strands hooks.

A ``DealStateTracker`` is attached to every Agent. On each
``AfterToolCallEvent`` it records, into ``agent.state``:

- ``tool_inputs`` — the union of every tool call's arguments this session,
  later wins. Whatever fields the tools' schemas define is what accumulates
  here; this module knows no field names.
- ``tool_results`` — each tool's most recent successful payload, keyed by bare
  tool name.

The session manager persists ``agent.state`` with the conversation, so all of
this survives turns and server restarts. Mapping any of it onto a UI contract
is deliberately NOT done here — that naming lives in ``wire.py``, the contract
adapter. If a tool grows a field tomorrow, this file is already handling it.

Gateway prefixes tool names with the target (``calc___calculate_irr``); keys
in ``tool_results`` use the bare suffix. Gateway Lambda targets return their
payload wrapped in a Lambda envelope (``{"statusCode": ..., "body": "<json>"}``),
sometimes as a ``{"json": ...}`` content block, sometimes as text —
``parse_tool_payload`` handles all of it.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from strands.hooks import AfterToolCallEvent, HookProvider, HookRegistry


def bare_tool_name(name: str) -> str:
    """``calc___calculate_irr`` → ``calculate_irr``."""
    return name.rsplit("___", 1)[-1]


def parse_tool_payload(content: list[dict]) -> Optional[Any]:
    """Parse a tool result's content blocks into the tool's actual payload."""
    payload: Any = None
    for block in content or []:
        if "json" in block:
            payload = block["json"]
            break
        if "text" in block:
            try:
                payload = json.loads(block["text"])
                break
            except (json.JSONDecodeError, TypeError):
                continue
    # Unwrap the Lambda envelope if present.
    if isinstance(payload, dict) and "statusCode" in payload and "body" in payload:
        body = payload["body"]
        if isinstance(body, str):
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return None
        return body
    return payload


class DealStateTracker(HookProvider):
    """Mirrors tool arguments and results into ``agent.state``, name-blind."""

    def register_hooks(self, registry: HookRegistry, **kwargs: Any) -> None:
        registry.add_callback(AfterToolCallEvent, self._on_tool_call)

    def _on_tool_call(self, event: AfterToolCallEvent) -> None:
        name = bare_tool_name(event.tool_use.get("name", ""))
        arguments = event.tool_use.get("input") or {}
        state = event.agent.state

        if arguments:
            state.set("tool_inputs", {**(state.get("tool_inputs") or {}), **arguments})

        if event.result.get("status") == "success":
            payload = parse_tool_payload(event.result.get("content", []))
            if payload is not None:
                results = {**(state.get("tool_results") or {}), name: payload}
                state.set("tool_results", results)
