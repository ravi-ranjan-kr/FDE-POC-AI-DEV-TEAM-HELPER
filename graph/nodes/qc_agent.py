"""
graph/nodes/qc_agent.py
Node 4: Quality Control (QC) Agent

Reviews generated code against requirements using GPT-4o with Pydantic
structured output. The .with_structured_output(QCVerdict) call enforces
the JSON schema at the OpenAI API level — guaranteeing a typed response.

"""
import os
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from models.qc_output import QCVerdict
from graph.state import DevTeamState

_llm = AzureChatOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
    openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    max_completion_tokens=8192,   # Larger budget — reasoning tokens eat into this
    reasoning_effort="medium"  # Replaces temperature=0.3
)

# Bind structured output — GPT-4o enforces QCVerdict JSON schema at API level
_qc_llm = _llm.with_structured_output(QCVerdict)

QC_SYSTEM_PROMPT = """You are a Senior QA Engineer and Code Reviewer.

Evaluate the provided Python code against the requirements specification.

Assess the following criteria:
1. CORRECTNESS — Does the code fulfill ALL stated requirements and user stories?
2. CODE QUALITY — Clean code, SOLID principles, DRY, meaningful names
3. SECURITY — No hardcoded secrets, SQL injection risks, or XSS vulnerabilities
4. TEST COVERAGE — Are unit tests present, meaningful, and covering edge cases?
5. ERROR HANDLING — Proper exception handling, logging, no bare except clauses
6. TYPE SAFETY — Type hints present on all functions and methods

Scoring:
- 0.0 to 0.49: Poor — major issues, significant rework needed
- 0.50 to 0.74: Fair — some issues, targeted fixes needed
- 0.75 to 0.89: Good — minor issues, PASS with notes
- 0.90 to 1.0: Excellent — production ready, PASS

PASS threshold: score >= 0.75
Be specific and actionable in your feedback."""


def qc_agent_node(state: DevTeamState) -> dict:
    """
    Node 4: QC Agent.

    Args:
        state: Pipeline state with requirements_doc and generated_code

    Returns:
        dict with qc_passed, qc_score, qc_feedback, qc_issues
    """
    iteration = state.get("dev_iteration", 1)
    print(f"[QC AGENT] Reviewing code (iteration {iteration})...")

    messages = [
        SystemMessage(content=QC_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"## Requirements Specification\n\n{state['requirements_doc']}\n\n"
                f"---\n\n"
                f"## Code to Review\n\n{state['generated_code']}"
            )
        ),
    ]

    # Returns a validated QCVerdict Pydantic object directly
    verdict: QCVerdict = _qc_llm.invoke(messages)

    passed = verdict.verdict == "PASS"
    status_emoji = "✅" if passed else "❌"
    print(
        f"[QC AGENT] {status_emoji} Verdict: {verdict.verdict} "
        f"| Score: {verdict.score:.2f} "
        f"| Issues: {len(verdict.issues)}"
    )

    return {
        "qc_passed": passed,
        "qc_score": verdict.score,
        "qc_feedback": verdict.feedback,
        "qc_issues": verdict.issues,
    }
