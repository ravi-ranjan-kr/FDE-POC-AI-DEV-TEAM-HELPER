"""
graph/nodes/dev_agent.py
Node 3: Developer Agent

FIXES FOR gpt-5-mini (August 2026):
  1. reasoning_effort moved OUT of model_kwargs → direct parameter
  2. max_tokens replaced with max_completion_tokens
  3. temperature removed entirely
  4. response.content empty guard added with retry logic
  5. _extract_content() handles list-format responses from LangChain
"""
import os
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from graph.state import DevTeamState


def _make_llm(reasoning_effort: str = "high", max_completion_tokens: int = 10000):
    """
    Factory for gpt-5-mini compatible AzureChatOpenAI client.

    CRITICAL FIXES:
       reasoning_effort as DIRECT kwarg — NOT inside model_kwargs
         Avoids: UserWarning: Parameters {reasoning_effort} should be specified explicitly
       max_completion_tokens — NOT max_tokens (rejected on reasoning models)
       No temperature, top_p, presence_penalty, frequency_penalty
    """
    return AzureChatOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
        openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
        max_completion_tokens=max_completion_tokens,
        reasoning_effort=reasoning_effort,
    )


DEV_SYSTEM_PROMPT = """You are a Senior Software Engineer with 10+ years of Python experience.

Given requirements and user stories, generate complete working code.

You MUST produce ALL of the following in your response:

## Implementation

```python
[Complete Python implementation here]
```

## Unit Tests

```python
[Complete pytest unit tests here]
```

## Implementation Notes
[Brief explanation of key design decisions]

Rules:
- Use type hints on all functions
- Add docstrings to all classes and functions
- Use proper error handling with specific exception types
- Use Python logging module (not print statements)
- Follow SOLID and DRY principles
- If QC feedback is provided, address ALL issues listed"""


def _extract_content(response) -> str:
    """
    Safely extract text content from gpt-5-mini response.

    gpt-5-mini can return content as:
      - str                    → normal case
      - list of dicts          → [{"type": "text", "text": "..."}, ...]
      - empty string ""        → all tokens used for internal reasoning

    If empty: caller should retry with lower reasoning_effort.
    """
    content = response.content

    # Handle list format returned by some LangChain versions
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        content = "\n".join(parts)

    return content.strip() if content else ""


def dev_agent_node(state: DevTeamState) -> dict:
    """
    Node 3: Developer Agent.

    Args:
        state: Pipeline state — must contain requirements_doc from Node 2

    Returns:
        dict with generated_code and incremented dev_iteration
    """
    iteration = state.get("dev_iteration", 0)
    print(f"[DEV AGENT] Generating code (iteration {iteration + 1})...")

    # Guard: ensure requirements_doc is present
    requirements = state.get("requirements_doc")
    if not requirements:
        print("[DEV AGENT] ERROR: requirements_doc is None — PO Agent must run first")
        return {
            "generated_code": "ERROR: No requirements provided. Run PO Agent first.",
            "dev_iteration": iteration + 1,
            "messages": [],
        }

    # Build prompt — include QC feedback on retry iterations
    user_content = f"## Requirements\n\n{requirements}"

    if iteration > 0 and state.get("qc_feedback"):
        issues_text = "\n".join(
            f"  - {issue}" for issue in (state.get("qc_issues") or [])
        )
        user_content += (
            f"\n\n---\n\n"
            f"## Previous Attempt (Iteration {iteration}) — QC FAILED\n\n"
            f"### Code That Was Rejected\n\n```python\n{state.get('generated_code', '')}\n```\n\n"
            f"### QC Feedback\n\n{state['qc_feedback']}\n\n"
            f"### Issues to Fix\n\n{issues_text}\n\n"
            f"---\n\nGenerate a corrected version addressing ALL issues above."
        )

    messages = [
        SystemMessage(content=DEV_SYSTEM_PROMPT),
        HumanMessage(content=user_content),
    ]

    # ── Attempt 1: high reasoning, large token budget ─────────────────────────
    llm = _make_llm(reasoning_effort="high", max_completion_tokens=10000)
    response = llm.invoke(messages)
    content = _extract_content(response)

    # ── Guard: empty → retry with medium reasoning_effort ────────────────────
    # reasoning_effort="high" uses many tokens internally, leaving fewer
    # for visible output. Lowering frees up more output tokens.
    if not content or len(content) < 50:
        print(
            f"[DEV AGENT] WARNING: Short response ({len(content)} chars). "
            f"Retrying with reasoning_effort=medium, max_completion_tokens=16000..."
        )
        llm_retry = _make_llm(reasoning_effort="medium", max_completion_tokens=16000)
        response = llm_retry.invoke(messages)
        content = _extract_content(response)

    # ── Guard: still empty → final retry with low reasoning_effort ───────────
    if not content or len(content) < 50:
        print(
            f"[DEV AGENT] WARNING: Still short ({len(content)} chars). "
            f"Final retry with reasoning_effort=low..."
        )
        llm_final = _make_llm(reasoning_effort="low", max_completion_tokens=16000)
        response = llm_final.invoke(messages)
        content = _extract_content(response)

    print(
        f"[DEV AGENT] Code generated (iteration {iteration + 1}). "
        f"Response: {len(content)} chars"
    )

    return {
        "generated_code": content,
        "dev_iteration": iteration + 1,
        "messages": [response],
    }
