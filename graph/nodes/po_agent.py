"""
graph/nodes/po_agent.py
Node 2: Product Owner (PO) Agent

Transforms sanitized business requirements into:
  - Structured requirements document (functional + non-functional)
  - Gherkin-style user stories
  - Acceptance criteria and edge cases
  - Technical constraints

FIXES FOR gpt-5-mini (reasoning model):
  1. Removed temperature=0.3         → not supported on reasoning models
  2. Changed max_tokens=4096         → max_completion_tokens=8192
     (reasoning models need larger budget — tokens shared with reasoning chain)
  3. Added reasoning_effort="medium" → replaces temperature control
  4. Fixed user story parser          → regex handles numbered/bold/indented formats
  5. Added response.content guard     → handles empty reasoning-only responses
"""
import os
import re
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from graph.state import DevTeamState

# ── LLM Client — gpt-5-mini compatible ───────────────────────────────────────
# KEY FIXES:
#   max_completion_tokens (NOT max_tokens — reasoning models reject max_tokens)
#   reasoning_effort via model_kwargs (NOT temperature)
#   No temperature, top_p, presence_penalty, frequency_penalty
_llm = AzureChatOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
    openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    max_completion_tokens=8192,   # Larger budget — reasoning tokens eat into this
    model_kwargs={
        "reasoning_effort": "medium"  # Replaces temperature=0.3
    }
)

PO_SYSTEM_PROMPT = """You are a Senior Product Owner at a software company.
Transform the given business requirement into a complete, developer-ready specification.

You MUST produce ALL of the following sections in your response:

## Functional Requirements
[Numbered list of specific functional requirements]

## Non-Functional Requirements
[Performance, security, scalability, reliability requirements]

## User Stories
[Format each story EXACTLY as: "As a [role], I want [feature] so that [benefit]"]
[Write at least 3 user stories]

## Acceptance Criteria
[Measurable, testable criteria for each user story]

## Technical Constraints
[Technology stack, dependencies, assumptions]

Be specific, unambiguous, and developer-friendly. Use plain text, not excessive markdown."""


def _extract_user_stories(content: str) -> list[str]:
    """
    Extract user stories from PO Agent response.

    Handles gpt-5-mini formatting variations:
      - Plain:    "As a developer, I want..."
      - Numbered: "1. As a developer, I want..."
      - Bulleted: "- As a developer, I want..."
      - Bold:     "**As a developer**, I want..."
      - Indented: "  As a developer, I want..."
    """
    stories = []
    for line in content.split("\n"):
        # Strip common markdown prefixes: numbers, bullets, bold markers, whitespace
        cleaned = re.sub(r"^[\s\-*>]+", "", line)          # leading bullets/spaces
        cleaned = re.sub(r"^\d+\.\s*", "", cleaned)        # leading "1. "
        cleaned = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", cleaned)  # **bold** markers

        if re.search(r"(?i)^as a\b", cleaned.strip()):
            story = cleaned.strip()
            if len(story) > 10:  # Filter out fragment lines
                stories.append(story)

    return stories


def po_agent_node(state: DevTeamState) -> dict:
    """
    Node 2: PO Agent.

    Args:
        state: Pipeline state — must contain sanitized_input

    Returns:
        dict with requirements_doc and user_stories
    """
    print("[PO AGENT] Analyzing requirements and generating user stories...")

    # Guard: ensure sanitized_input is present
    sanitized = state.get("sanitized_input") or state.get("raw_input", "")
    if not sanitized:
        print("[PO AGENT] WARNING: No input found in state — check Node 1 output")
        return {
            "requirements_doc": "ERROR: No input provided to PO Agent",
            "user_stories": [],
            "messages": [],
        }

    messages = [
        SystemMessage(content=PO_SYSTEM_PROMPT),
        HumanMessage(content=f"Business Requirement:\n\n{sanitized}"),
    ]

    response = _llm.invoke(messages)
    content = response.content

    # Guard: gpt-5-mini reasoning models can return empty content
    # if reasoning_effort consumed all tokens — increase max_completion_tokens if this happens
    if not content or len(content.strip()) < 50:
        print(f"[PO AGENT] WARNING: Response too short ({len(content)} chars) — "
              f"reasoning may have consumed token budget. Retrying with higher budget...")
        # Retry once with higher token budget
        retry_llm = AzureChatOpenAI(
            azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
            azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
            openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
            max_completion_tokens=16384,
            model_kwargs={"reasoning_effort": "low"}  # Lower effort = more output tokens
        )
        response = retry_llm.invoke(messages)
        content = response.content

    # Extract user stories using robust regex parser
    user_stories = _extract_user_stories(content)

    print(f"[PO AGENT] Generated {len(user_stories)} user stories.")
    print(f"[PO AGENT] Requirements doc: {len(content)} chars")

    return {
        "requirements_doc": content,
        "user_stories": user_stories,
        "messages": [response],
    }
