"""The HTTP wire contract — the ONE place that knows the UI's field names.

The camelCase request/response shapes the Next.js UI speaks — defined by the
original chat handler in ``cre-chatbot-amplify`` (``amplify/functions/
chat-handler/handler.ts``) and consumed via the UI's ``NEXT_PUBLIC_CHAT_URL``
seam. Everything upstream of this module is name-blind (see ``deal_state.py``):
tools accumulate their arguments and payloads generically, and this adapter
picks out what the UI contract asks for:

- ``irrResult`` — the ``calculate_irr`` tool's payload, passed through whole.
  The UI reads the four fields it knows; new calculator outputs flow to the
  client with no change here.
- ``propertyType`` — surfaced if any tool argument was named ``propertyType``.
- ``collectedFields`` — all accumulated tool arguments, keyed exactly as the
  tool schemas name them.

``calculate_irr`` here is a *contract* fact (which tool's payload the UI's
``irrResult`` slot means), not a schema restatement.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel
from strands.agent.state import AgentState


class ChatRequest(BaseModel):
    message: str = ""
    sessionId: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    sessionId: str
    propertyType: Optional[str] = None
    collectedFields: dict[str, Any]
    irrResult: Optional[dict[str, Any]] = None


def state_to_response(state: AgentState, response_text: str, session_id: str) -> ChatResponse:
    tool_inputs: dict[str, Any] = state.get("tool_inputs") or {}
    tool_results: dict[str, Any] = state.get("tool_results") or {}
    return ChatResponse(
        response=response_text,
        sessionId=session_id,
        propertyType=tool_inputs.get("propertyType"),
        collectedFields=tool_inputs,
        irrResult=tool_results.get("calculate_irr"),
    )
