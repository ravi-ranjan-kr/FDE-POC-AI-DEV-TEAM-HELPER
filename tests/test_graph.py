"""
tests/test_graph.py
Integration tests for the full LangGraph StateGraph.
Uses InMemorySaver — no external dependencies required.

Run: pytest tests/test_graph.py -v
"""
import pytest
from unittest.mock import patch, MagicMock
from langgraph.checkpoint.memory import InMemorySaver
from graph.graph_builder import build_graph


@pytest.fixture
def compiled_graph():
    """Fixture: compiled graph with InMemorySaver checkpointer."""
    checkpointer = InMemorySaver()
    return build_graph(checkpointer=checkpointer)


def test_graph_compiles_successfully(compiled_graph):
    """Graph should compile without errors."""
    assert compiled_graph is not None


def test_graph_has_correct_nodes(compiled_graph):
    """Graph should contain all 8 nodes (6 pipeline + blocked + force_deploy)."""
    node_names = list(compiled_graph.nodes.keys())
    expected = [
        "input_guardrail", "po_agent", "dev_agent",
        "qc_agent", "devops_agent", "output_guardrail",
        "blocked", "force_deploy"
    ]
    for node in expected:
        assert node in node_names, f"Missing node: {node}"


def test_blocked_input_never_reaches_po_agent(compiled_graph):
    """Blocked input should terminate at 'blocked' node — PO Agent never runs."""
    with patch("graph.nodes.input_guardrail._content_safety_client") as mock_cs, \
         patch("graph.nodes.input_guardrail._presidio_analyzer") as mock_analyzer:

        mock_cs.analyze_text.return_value = MagicMock(
            categories_analysis=[MagicMock(category="Hate", severity=6)]
        )
        mock_analyzer.analyze.return_value = []

        result = compiled_graph.invoke(
            {
                "raw_input": "harmful content here",
                "sanitized_input": "",
                "guardrail_blocked": False,
                "guardrail_reason": None,
                "dev_iteration": 0,
                "output_blocked": False,
                "messages": [],
            },
            {"configurable": {"thread_id": "test-blocked-001"}}
        )

    assert result["guardrail_blocked"] is True
    assert result.get("requirements_doc") is None  # PO Agent never ran
    assert "blocked" in result.get("final_output", "").lower()
