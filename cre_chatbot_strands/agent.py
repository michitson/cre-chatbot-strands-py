"""Agent factory.

One Agent per request, one session per conversation: ``FileSessionManager``
restores the conversation history and ``agent.state`` for the given session id
and persists everything the turn produced — no server-side session code. The
``DealStateTracker`` hook keeps the deal fields / IRR result mirrored into
``agent.state`` as tools run.
"""

from __future__ import annotations

from pathlib import Path

from strands import Agent
from strands.models import BedrockModel
from strands.session import FileSessionManager

from cre_chatbot_strands import config
from cre_chatbot_strands.deal_state import DealStateTracker

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.md").read_text(encoding="utf-8")


def build_agent(tools: list, session_id: str) -> Agent:
    return Agent(
        model=BedrockModel(
            model_id=config.MODEL_ID,
            region_name=config.AWS_REGION,
            temperature=0.3,
        ),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        session_manager=FileSessionManager(
            session_id=session_id, storage_dir=config.SESSIONS_DIR
        ),
        hooks=[DealStateTracker()],
        callback_handler=None,  # callers consume text via the result or stream_async
    )
