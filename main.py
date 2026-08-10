"""
main.py
Entry point for the AI Dev Team POC pipeline.

Usage:
    python main.py

    Or with a custom requirement:
    python main.py "Build a REST API for user authentication with JWT"

The pipeline accepts a natural language software requirement and produces:
  1. Structured user stories and requirements document
  2. Production-quality Python code with unit tests
  3. Dockerfile + GitHub Actions CI/CD + Azure deployment manifest
"""
import os
import sys
import uuid
import logging
from dotenv import load_dotenv

# Load .env before any Azure SDK imports
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

from tracing.otel_setup import configure_tracing
from checkpointing.saver import get_checkpointer
from graph.graph_builder import build_graph


# ── Default POC requirement (override via CLI arg or edit here) ───────────────
DEFAULT_REQUIREMENT = """
Build a REST API in Python using FastAPI that manages a simple Todo List application.

Requirements:
- CRUD operations: Create, Read, Update, Delete todo items
- Each todo item has: id, title, description, completed (bool), created_at timestamp
- SQLite database for persistence using SQLAlchemy ORM
- Input validation using Pydantic models
- Proper HTTP status codes (200, 201, 404, 422)
- Basic error handling with meaningful error messages
- Health check endpoint at GET /health
"""


def run_pipeline(requirement: str, thread_id: str = None) -> dict:
    """
    Runs the full AI Dev Team pipeline for a given software requirement.

    Args:
        requirement: Natural language software requirement
        thread_id: Optional session ID for checkpointing continuity.
                   Auto-generated if not provided.

    Returns:
        Final pipeline state dict containing all artifacts
    """
    # ── Configure tracing (connects to Azure AI Foundry if configured) ────────
    tracing_enabled = configure_tracing()
    if tracing_enabled:
        logger.info("Tracing enabled → Azure AI Foundry")
    else:
        logger.info("Tracing disabled (set APPLICATIONINSIGHTS_CONNECTION_STRING to enable)")

    # ── Initialize checkpointer ───────────────────────────────────────────────
    mode = os.getenv("CHECKPOINTER_MODE", "memory")
    checkpointer = get_checkpointer(mode)

    # ── Build and compile the graph ───────────────────────────────────────────
    graph = build_graph(checkpointer=checkpointer)

    # ── Set up invocation config ──────────────────────────────────────────────
    thread_id = thread_id or str(uuid.uuid4())
    config = {
        "configurable": {"thread_id": thread_id},
    }

    # ── Initial state ─────────────────────────────────────────────────────────
    initial_state = {
        "raw_input": requirement.strip(),
        "sanitized_input": "",
        "guardrail_blocked": False,
        "guardrail_reason": None,
        "requirements_doc": None,
        "user_stories": None,
        "generated_code": None,
        "dev_iteration": 0,
        "qc_passed": None,
        "qc_score": None,
        "qc_feedback": None,
        "qc_issues": None,
        "deployment_plan": None,
        "pipeline_yaml": None,
        "final_output": None,
        "output_blocked": False,
        "messages": [],
    }

    # ── Run the pipeline ──────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("AI DEV TEAM POC — Starting Pipeline")
    logger.info(f"Thread ID: {thread_id}")
    logger.info(f"Requirement: {requirement[:80]}...")
    logger.info("=" * 60)

    result = graph.invoke(initial_state, config)

    # ── Print results ─────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("PIPELINE COMPLETE")
    logger.info("=" * 60)

    if result.get("output_blocked") or result.get("guardrail_blocked"):
        logger.warning("Pipeline was BLOCKED by guardrail")
        print("\n" + "=" * 60)
        print("BLOCKED OUTPUT:")
        print("=" * 60)
        print(result.get("final_output", "No output — blocked by guardrail"))
    else:
        qc_score = result.get("qc_score")
        dev_iterations = result.get("dev_iteration", 0)
        logger.info(f"QC Score: {qc_score:.2f}" if qc_score else "Complete")
        logger.info(f"Dev iterations: {dev_iterations}")

        print("\n" + "=" * 60)
        print("FINAL OUTPUT:")
        print("=" * 60)
        final = result.get("final_output", "")
        # Print first 3000 chars to avoid terminal flood
        print(final[:3000])
        if len(final) > 3000:
            print(f"\n... [truncated — {len(final) - 3000} more characters]")
            print("Full output available in result['final_output']")

    return result


if __name__ == "__main__":
    # Allow passing requirement as CLI argument
    requirement = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else DEFAULT_REQUIREMENT
    result = run_pipeline(requirement)
