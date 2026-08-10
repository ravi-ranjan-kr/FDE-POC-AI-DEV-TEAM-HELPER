"""
checkpointing/saver.py
Checkpointer factory — returns the appropriate checkpointer based on mode.

POC:        InMemorySaver (built into LangGraph — no extra install)
Production: PostgresSaver (requires langgraph-checkpoint-postgres)

InMemorySaver stores the full DevTeamState after every node execution.
On failure, re-invoking with the same thread_id resumes from the last
successful checkpoint — no re-running completed nodes.
"""
import os
from langgraph.checkpoint.memory import InMemorySaver


def get_checkpointer(mode: str = "memory"):
    """
    Factory function returning the appropriate LangGraph checkpointer.

    Args:
        mode: "memory" for POC (default), "postgres" for production

    Returns:
        Configured checkpointer implementing BaseCheckpointSaver

    Note:
        PostgresSaver is commented out — add langgraph-checkpoint-postgres
        and psycopg[binary] to requirements.txt when moving to production.
    """
    if mode == "postgres":
        # ── Production path (uncomment when ready) ────────────────────────────
        # from langgraph.checkpoint.postgres import PostgresSaver
        # db_uri = os.environ["POSTGRES_URI"]
        # checkpointer = PostgresSaver.from_conn_string(db_uri).__enter__()
        # checkpointer.setup()  # Creates tables — idempotent, safe on every startup
        # return checkpointer
        raise NotImplementedError(
            "PostgresSaver not configured for POC. "
            "Add langgraph-checkpoint-postgres to requirements.txt "
            "and set POSTGRES_URI in .env to enable production checkpointing."
        )

    # ── POC path: InMemorySaver (built into langgraph — no extra install) ─────
    print("[CHECKPOINTER] Using InMemorySaver (POC mode — state lost on restart)")
    return InMemorySaver()
