"""
graph/graph_builder.py
LangGraph StateGraph construction and conditional routing logic.

Graph topology:
  START
    └─► input_guardrail
          ├─► [BLOCKED] blocked ──► END
          └─► [PASS] po_agent
                └─► dev_agent
                      └─► qc_agent
                            ├─► [PASS] devops_agent ──► output_guardrail ──► END
                            ├─► [FAIL, iter < 3] dev_agent (retry loop)
                            └─► [FAIL, iter >= 3] force_deploy ──► output_guardrail ──► END
"""
from typing import Literal
from langgraph.graph import StateGraph, START, END
from langgraph.types import RetryPolicy
from graph.state import DevTeamState
from graph.nodes.input_guardrail import input_guardrail_node
from graph.nodes.po_agent import po_agent_node
from graph.nodes.dev_agent import dev_agent_node
from graph.nodes.qc_agent import qc_agent_node
from graph.nodes.devops_agent import devops_agent_node
from graph.nodes.output_guardrail import output_guardrail_node

# Maximum QC retry iterations before force-deploying best-effort output
MAX_DEV_RETRIES = 3


# ── Routing Functions (pure state inspection — no LLM calls) ──────────────────

def route_after_input_guardrail(
    state: DevTeamState,
) -> Literal["po_agent", "blocked"]:
    """Route to PO Agent if input is safe; terminate if blocked."""
    if state.get("guardrail_blocked"):
        return "blocked"
    return "po_agent"


def route_after_qc(
    state: DevTeamState,
) -> Literal["devops_agent", "dev_agent", "force_deploy"]:
    """
    QC retry loop routing logic:
      - PASS → DevOps Agent
      - FAIL + retries remaining → Dev Agent (with feedback in state)
      - FAIL + max retries exhausted → Force Deploy (best-effort output)
    """
    if state.get("qc_passed"):
        return "devops_agent"
    if state.get("dev_iteration", 0) < MAX_DEV_RETRIES:
        return "dev_agent"
    print(f"[ROUTER] Max retries ({MAX_DEV_RETRIES}) reached. Force deploying best-effort output.")
    return "force_deploy"


# ── Terminal Nodes ────────────────────────────────────────────────────────────

def blocked_node(state: DevTeamState) -> dict:
    """Terminal node for blocked inputs — returns rejection message."""
    return {
        "final_output": (
            f"🚫 Request blocked by input guardrail.\n"
            f"Reason: {state.get('guardrail_reason', 'Policy violation')}\n"
            f"Please revise your requirement and try again."
        ),
        "output_blocked": True,
    }


def force_deploy_node(state: DevTeamState) -> dict:
    """
    Terminal node for max QC retries exceeded.
    Passes best-effort output to output guardrail with a warning.
    """
    return {
        "deployment_plan": (
            f"⚠️ WARNING: Code did not pass QC after {MAX_DEV_RETRIES} iterations.\n"
            f"Manual review is REQUIRED before any deployment.\n\n"
            f"Last QC Score: {state.get('qc_score', 'N/A')}\n"
            f"Outstanding Issues:\n"
            + "\n".join(f"  - {i}" for i in (state.get("qc_issues") or ["Unknown"]))
        )
    }


# ── Graph Builder ─────────────────────────────────────────────────────────────

def build_graph(checkpointer=None):
    """
    Constructs and compiles the 6-node AI Dev Team StateGraph.

    Args:
        checkpointer: InMemorySaver (POC) or PostgresSaver (production).
                      Defaults to None (no checkpointing).

    Returns:
        CompiledStateGraph ready for .invoke() or .stream()
    """
    builder = StateGraph(DevTeamState)

    # ── Register Nodes with RetryPolicy for transient Azure API errors ────────
    builder.add_node(
        "input_guardrail", input_guardrail_node,
        retry_policy=RetryPolicy(max_attempts=2)
    )
    builder.add_node(
        "po_agent", po_agent_node,
        retry_policy=RetryPolicy(max_attempts=3)
    )
    builder.add_node(
        "dev_agent", dev_agent_node,
        retry_policy=RetryPolicy(max_attempts=3)
    )
    builder.add_node(
        "qc_agent", qc_agent_node,
        retry_policy=RetryPolicy(max_attempts=2)
    )
    builder.add_node(
        "devops_agent", devops_agent_node,
        retry_policy=RetryPolicy(max_attempts=3)
    )
    builder.add_node(
        "output_guardrail", output_guardrail_node,
        retry_policy=RetryPolicy(max_attempts=2)
    )
    builder.add_node("blocked", blocked_node)
    builder.add_node("force_deploy", force_deploy_node)

    # ── Define Edges ──────────────────────────────────────────────────────────
    # Entry point
    builder.add_edge(START, "input_guardrail")

    # Conditional: input guardrail → PO Agent OR blocked
    builder.add_conditional_edges(
        "input_guardrail",
        route_after_input_guardrail,
        {"po_agent": "po_agent", "blocked": "blocked"},
    )

    # Linear: PO Agent → Dev Agent
    builder.add_edge("po_agent", "dev_agent")

    # Linear: Dev Agent → QC Agent
    builder.add_edge("dev_agent", "qc_agent")

    # Conditional: QC Agent → DevOps | Dev (retry) | Force Deploy
    builder.add_conditional_edges(
        "qc_agent",
        route_after_qc,
        {
            "devops_agent": "devops_agent",
            "dev_agent": "dev_agent",
            "force_deploy": "force_deploy",
        },
    )

    # Linear: DevOps Agent → Output Guardrail
    builder.add_edge("devops_agent", "output_guardrail")

    # Linear: Force Deploy → Output Guardrail
    builder.add_edge("force_deploy", "output_guardrail")

    # Terminal edges
    builder.add_edge("output_guardrail", END)
    builder.add_edge("blocked", END)

    return builder.compile(
        checkpointer=checkpointer,
        name="AI-Dev-Team-POC",
    )
