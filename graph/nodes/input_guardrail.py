"""
graph/nodes/input_guardrail.py
Node 1: Input Guardrail

Dual-layer protection before any text reaches GPT-4o:
  Layer 1 — Azure Content Safety: blocks hate/violence/sexual/self-harm above threshold
  Layer 2 — Microsoft Presidio: detects and redacts PII (email, phone, SSN, CC, etc.)

Clients are initialized once at module level (not per-call) for performance.
"""
import os
from azure.ai.contentsafety import ContentSafetyClient
from azure.ai.contentsafety.models import AnalyzeTextOptions
from azure.core.credentials import AzureKeyCredential
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from graph.state import DevTeamState

# ── Module-level client initialization (singleton pattern) ────────────────────
_content_safety_client = ContentSafetyClient(
    endpoint=os.environ["CONTENT_SAFETY_ENDPOINT"],
    credential=AzureKeyCredential(os.environ["CONTENT_SAFETY_KEY"])
)
_presidio_analyzer = AnalyzerEngine()
_presidio_anonymizer = AnonymizerEngine()

# Severity scale: 0=safe, 2=low, 4=medium, 6=high
# Block at medium (4) and above
SEVERITY_THRESHOLD = 4

# PII entity types to detect and redact
PII_ENTITIES = [
    "PERSON",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "US_SSN",
    "IP_ADDRESS",
    "LOCATION",
    "NRP",
    "IBAN_CODE",
    "US_PASSPORT",
    "US_DRIVER_LICENSE",
]


def input_guardrail_node(state: DevTeamState) -> dict:
    """
    Node 1: Input Guardrail.

    Args:
        state: Current pipeline state with raw_input

    Returns:
        dict with guardrail_blocked, guardrail_reason, sanitized_input
    """
    raw_text = state["raw_input"]

    # ── Layer 1: Azure Content Safety ─────────────────────────────────────────
    try:
        cs_response = _content_safety_client.analyze_text(
            AnalyzeTextOptions(text=raw_text)
        )
        for item in cs_response.categories_analysis:
            if item.severity >= SEVERITY_THRESHOLD:
                print(f"[INPUT GUARDRAIL] BLOCKED — {item.category} severity={item.severity}")
                return {
                    "guardrail_blocked": True,
                    "guardrail_reason": (
                        f"Content Safety blocked: category={item.category}, "
                        f"severity={item.severity}"
                    ),
                    "sanitized_input": "",
                }
    except Exception as e:
        # Fail-open on API error — log and continue with PII check
        print(f"[INPUT GUARDRAIL] WARNING: Content Safety API error: {e}. Continuing with PII check.")

    # ── Layer 2: Presidio PII Detection & Redaction ───────────────────────────
    analyzer_results = _presidio_analyzer.analyze(
        text=raw_text,
        language="en",
        entities=PII_ENTITIES,
    )

    anonymized = _presidio_anonymizer.anonymize(
        text=raw_text,
        analyzer_results=analyzer_results,
        operators={"DEFAULT": OperatorConfig("replace", {"new_value": "<REDACTED>"})},
    )

    if analyzer_results:
        detected = list({r.entity_type for r in analyzer_results})
        print(f"[INPUT GUARDRAIL] PII detected and redacted: {detected}")
    else:
        print("[INPUT GUARDRAIL] No PII detected. Input is clean.")

    print("[INPUT GUARDRAIL] PASSED — forwarding sanitized input to PO Agent.")
    return {
        "guardrail_blocked": False,
        "guardrail_reason": None,
        "sanitized_input": anonymized.text,
    }
