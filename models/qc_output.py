"""
models/qc_output.py
Pydantic structured output schema for the QC Agent.

GPT-4o uses this schema via .with_structured_output(QCVerdict) which
enforces the JSON schema at the OpenAI API level — not just post-hoc parsing.
This guarantees a typed QCVerdict object is always returned.
"""
from pydantic import BaseModel, Field
from typing import Literal


class QCVerdict(BaseModel):
    """
    Structured output schema enforced at the GPT-4o API level.
    .with_structured_output() translates this to OpenAI response_format JSON schema.
    """

    verdict: Literal["PASS", "FAIL"] = Field(
        description="Binary quality verdict. PASS requires score >= 0.75"
    )
    score: float = Field(
        ge=0.0,
        le=1.0,
        description="Overall quality score from 0.0 (worst) to 1.0 (best)"
    )
    issues: list[str] = Field(
        default_factory=list,
        description="Specific issues found. Empty list if verdict is PASS"
    )
    feedback: str = Field(
        description="Actionable, developer-friendly feedback for the Dev Agent to address on retry"
    )
    security_concerns: list[str] = Field(
        default_factory=list,
        description="Security vulnerabilities identified (SQL injection, hardcoded secrets, etc.)"
    )
    test_coverage_notes: str = Field(
        description="Assessment of unit test presence, quality, and coverage in the generated code"
    )
