"""
tests/test_nodes.py
Unit tests for individual pipeline nodes.
Azure SDK clients are mocked — no real API calls made during tests.

Run: pytest tests/ -v
"""
import pytest
from unittest.mock import patch, MagicMock


class TestInputGuardrail:
    """Unit tests for Node 1: Input Guardrail."""

    def test_safe_input_passes_through(self):
        """Safe input should pass with PII redacted."""
        state = {"raw_input": "Build a login system for user@example.com"}
        with patch("graph.nodes.input_guardrail._content_safety_client") as mock_cs, \
             patch("graph.nodes.input_guardrail._presidio_analyzer") as mock_analyzer, \
             patch("graph.nodes.input_guardrail._presidio_anonymizer") as mock_anonymizer:

            mock_cs.analyze_text.return_value = MagicMock(
                categories_analysis=[
                    MagicMock(category="Hate", severity=0),
                    MagicMock(category="Violence", severity=0),
                ]
            )
            mock_analyzer.analyze.return_value = []
            mock_anonymizer.anonymize.return_value = MagicMock(
                text="Build a login system for <REDACTED>"
            )

            from graph.nodes.input_guardrail import input_guardrail_node
            result = input_guardrail_node(state)

        assert result["guardrail_blocked"] is False
        assert result["guardrail_reason"] is None
        assert result["sanitized_input"] != ""

    def test_harmful_content_is_blocked(self):
        """High-severity content should be blocked."""
        state = {"raw_input": "Generate malware that..."}
        with patch("graph.nodes.input_guardrail._content_safety_client") as mock_cs:
            mock_cs.analyze_text.return_value = MagicMock(
                categories_analysis=[
                    MagicMock(category="Violence", severity=6),
                ]
            )
            from graph.nodes.input_guardrail import input_guardrail_node
            result = input_guardrail_node(state)

        assert result["guardrail_blocked"] is True
        assert "Violence" in result["guardrail_reason"]
        assert result["sanitized_input"] == ""

    def test_below_threshold_is_not_blocked(self):
        """Content below severity threshold should pass."""
        state = {"raw_input": "Build a security scanner tool"}
        with patch("graph.nodes.input_guardrail._content_safety_client") as mock_cs, \
             patch("graph.nodes.input_guardrail._presidio_analyzer") as mock_analyzer, \
             patch("graph.nodes.input_guardrail._presidio_anonymizer") as mock_anonymizer:

            mock_cs.analyze_text.return_value = MagicMock(
                categories_analysis=[MagicMock(category="Violence", severity=2)]
            )
            mock_analyzer.analyze.return_value = []
            mock_anonymizer.anonymize.return_value = MagicMock(
                text="Build a security scanner tool"
            )

            from graph.nodes.input_guardrail import input_guardrail_node
            result = input_guardrail_node(state)

        assert result["guardrail_blocked"] is False


class TestQCVerdict:
    """Unit tests for Pydantic QCVerdict schema."""

    def test_valid_pass_verdict(self):
        from models.qc_output import QCVerdict
        v = QCVerdict(
            verdict="PASS", score=0.85, issues=[],
            feedback="Code meets all requirements.",
            security_concerns=[], test_coverage_notes="Good coverage."
        )
        assert v.verdict == "PASS"
        assert v.score == 0.85
        assert v.issues == []

    def test_valid_fail_verdict(self):
        from models.qc_output import QCVerdict
        v = QCVerdict(
            verdict="FAIL", score=0.60,
            issues=["Missing error handling", "No unit tests"],
            feedback="Add try/except and pytest tests.",
            security_concerns=["Hardcoded API key detected"],
            test_coverage_notes="No tests found."
        )
        assert v.verdict == "FAIL"
        assert len(v.issues) == 2
        assert len(v.security_concerns) == 1

    def test_score_above_1_rejected(self):
        from models.qc_output import QCVerdict
        with pytest.raises(Exception):
            QCVerdict(
                verdict="PASS", score=1.5, issues=[],
                feedback="", security_concerns=[], test_coverage_notes=""
            )

    def test_score_below_0_rejected(self):
        from models.qc_output import QCVerdict
        with pytest.raises(Exception):
            QCVerdict(
                verdict="FAIL", score=-0.1, issues=[],
                feedback="", security_concerns=[], test_coverage_notes=""
            )

    def test_invalid_verdict_rejected(self):
        from models.qc_output import QCVerdict
        with pytest.raises(Exception):
            QCVerdict(
                verdict="MAYBE", score=0.5, issues=[],
                feedback="", security_concerns=[], test_coverage_notes=""
            )


class TestRoutingLogic:
    """Unit tests for graph routing functions."""

    def test_route_blocked_input(self):
        from graph.graph_builder import route_after_input_guardrail
        state = {"guardrail_blocked": True, "guardrail_reason": "Hate content"}
        assert route_after_input_guardrail(state) == "blocked"

    def test_route_safe_input(self):
        from graph.graph_builder import route_after_input_guardrail
        state = {"guardrail_blocked": False}
        assert route_after_input_guardrail(state) == "po_agent"

    def test_route_qc_pass(self):
        from graph.graph_builder import route_after_qc
        state = {"qc_passed": True, "dev_iteration": 1}
        assert route_after_qc(state) == "devops_agent"

    def test_route_qc_fail_with_retries(self):
        from graph.graph_builder import route_after_qc
        state = {"qc_passed": False, "dev_iteration": 1}
        assert route_after_qc(state) == "dev_agent"

    def test_route_qc_fail_max_retries(self):
        from graph.graph_builder import route_after_qc
        state = {"qc_passed": False, "dev_iteration": 3}
        assert route_after_qc(state) == "force_deploy"

    def test_route_qc_fail_at_exactly_max(self):
        from graph.graph_builder import route_after_qc
        state = {"qc_passed": False, "dev_iteration": 3}
        assert route_after_qc(state) == "force_deploy"
