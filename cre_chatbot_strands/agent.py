"""Agent factory.

One Agent per request, one session per conversation. Constructing a fresh
Agent per HTTP request keeps the server stateless and sidesteps Strands'
one-invocation-per-Agent-instance concurrency rule; ``FileSessionManager``
makes that cheap by rehydrating the conversation history and ``agent.state``
for the given session id and persisting whatever the turn produced — no
hand-written session code anywhere in this repo. The ``DealStateTracker`` hook
mirrors tool traffic into ``agent.state`` as tools run (see ``deal_state.py``).

The system prompt is loaded from ``system_prompt.md`` beside this file; it
describes the analyst workflow and deliberately never lists tool fields — the
tool schemas fetched from the Gateways are the single source of truth for
those.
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
