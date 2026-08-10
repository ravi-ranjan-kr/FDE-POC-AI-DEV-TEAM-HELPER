"""
graph/state.py
Shared TypedDict state schema flowing through all 6 LangGraph nodes.
Each node reads what it needs and writes only its own output fields.
"""
from typing import Annotated, Optional, Literal
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage


class DevTeamState(TypedDict):
    """
    Single shared state object for the entire AI Dev Team pipeline.

    Design principles:
    - raw_input is NEVER passed to any LLM — only sanitized_input is
    - add_messages reducer on messages APPENDS rather than overwrites
    - dev_iteration tracks QC retry loop (max 3)
    - output_blocked prevents unsafe content from reaching the user
    """

    # ── Input ─────────────────────────────────────────────────────────────────
    raw_input: str                          # Original user requirement (pre-guardrail)
    sanitized_input: str                    # PII-anonymized, safety-cleared input
    guardrail_blocked: bool                 # True if input guardrail blocked the request
    guardrail_reason: Optional[str]         # Human-readable reason for block

    # ── PO Agent Output ───────────────────────────────────────────────────────
    requirements_doc: Optional[str]         # Full structured requirements in Markdown
    user_stories: Optional[list[str]]       # Extracted "As a..." user story strings

    # ── Dev Agent Output ──────────────────────────────────────────────────────
    generated_code: Optional[str]           # Python code + unit tests artifact
    dev_iteration: int                      # Retry counter — max 3 before force deploy

    # ── QC Agent Output ───────────────────────────────────────────────────────
    qc_passed: Optional[bool]               # True = PASS, False = FAIL
    qc_score: Optional[float]              # Quality score 0.0 (worst) to 1.0 (best)
    qc_feedback: Optional[str]             # Actionable feedback for Dev Agent on retry
    qc_issues: Optional[list[str]]         # Specific issues list for Dev Agent

    # ── DevOps Agent Output ───────────────────────────────────────────────────
    deployment_plan: Optional[str]          # Full deployment artifact (Dockerfile + CI/CD)
    pipeline_yaml: Optional[str]           # Extracted GitHub Actions YAML

    # ── Output Guardrail ──────────────────────────────────────────────────────
    final_output: Optional[str]            # Safety-cleared final response to user
    output_blocked: bool                   # True if output guardrail blocked the result

    # ── Conversation History (append-only via add_messages reducer) ───────────
    messages: Annotated[list[AnyMessage], add_messages]
