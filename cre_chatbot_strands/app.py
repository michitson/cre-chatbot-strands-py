"""The chat service.

Two ways in, same conversation state:

- ``POST /chat`` — buffered JSON turn (the UI contract).
- ``POST /chat/stream`` — the same request shape, answered as Server-Sent
  Events: one ``{"delta": ...}`` event per generated text chunk, then a
  terminal ``{"done": true, ...}`` event carrying the full ``ChatResponse``.

The Gateway MCP clients start once (lifespan) and stay open; per request an
Agent is rebuilt from its file-backed session, so any turn — buffered or
streamed — can resume any conversation, across server restarts.
"""

from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from cre_chatbot_strands.agent import build_agent
from cre_chatbot_strands.auth import authenticate
from cre_chatbot_strands.gateway import GatewayToolbox
from cre_chatbot_strands.wire import ChatRequest, state_to_response

load_dotenv()

# File-backed sessions become directory names; keep ids path-safe.
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _final_text(message: dict) -> str:
    return "".join(block.get("text", "") for block in message.get("content", []))


def create_app(toolbox: GatewayToolbox | None = None) -> FastAPI:
    toolbox = toolbox or GatewayToolbox()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        toolbox.start()
        yield
        toolbox.stop()

    app = FastAPI(title="cre-chatbot-strands-py", version="0.2.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["POST", "GET", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    def _gate(request: Request, body: ChatRequest):
        """Auth + session-id validation shared by both chat endpoints."""
        error = authenticate(request.headers)
        if error:
            return None, JSONResponse({"error": error}, status_code=401)
        session_id = body.sessionId or str(uuid4())
        if not _SESSION_ID_RE.match(session_id):
            return None, JSONResponse({"error": "Invalid sessionId"}, status_code=400)
        return session_id, None

    @app.get("/health")
    def health():
        return {
            "status": "healthy",
            "version": "0.2.0",
            "backend": "python-strands",
            "tools": toolbox.tool_names,
        }

    # Sync handler on purpose: FastAPI runs it in a worker thread, and the
    # agent call (Bedrock + MCP tool round-trips) is blocking.
    @app.post("/chat")
    def chat(request: Request, body: ChatRequest):
        session_id, error_response = _gate(request, body)
        if error_response:
            return error_response

        agent = build_agent(toolbox.tools, session_id)
        result = agent(body.message)
        return state_to_response(agent.state, _final_text(result.message), session_id)

    @app.post("/chat/stream")
    async def chat_stream(request: Request, body: ChatRequest):
        session_id, error_response = _gate(request, body)
        if error_response:
            return error_response

        agent = build_agent(toolbox.tools, session_id)

        async def events():
            async for event in agent.stream_async(body.message):
                delta = event.get("data")
                if isinstance(delta, str) and delta:
                    yield f"data: {json.dumps({'delta': delta})}\n\n"
            closing = state_to_response(agent.state, "", session_id).model_dump()
            closing.pop("response")  # the text already streamed as deltas
            yield f"data: {json.dumps({'done': True, **closing})}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


app = create_app()
