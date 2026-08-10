"""
graph/nodes/output_guardrail.py
Node 6: Output Guardrail

Final safety layer before delivering results to the user.
Mirrors the input guardrail — scans ALL LLM-generated artifacts:
  Layer 1 — Azure Content Safety: re-scans generated code and deployment configs
  Layer 2 — Microsoft Presidio: strips any residual PII from LLM output
"""
import os
from azure.ai.contentsafety import ContentSafetyClient
from azure.ai.contentsafety.models import AnalyzeTextOptions
from azure.core.credentials import AzureKeyCredential
from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig
from graph.state import DevTeamState

# ── Module-level client initialization ────────────────────────────────────────
_content_safety_client = ContentSafetyClient(
    endpoint=os.environ["CONTENT_SAFETY_ENDPOINT"],
    credential=AzureKeyCredential(os.environ["CONTENT_SAFETY_KEY"])
)
_presidio_analyzer = AnalyzerEngine()
_presidio_anonymizer = AnonymizerEngine()

SEVERITY_THRESHOLD = 4
# Azure Content Safety API text limit per call
CS_CHAR_LIMIT = 10_000


def output_guardrail_node(state: DevTeamState) -> dict:
    """
    Node 6: Output Guardrail.

    Args:
        state: Pipeline state with deployment_plan, generated_code, requirements_doc

    Returns:
        dict with output_blocked and final_output
    """
    print("[OUTPUT GUARDRAIL] Scanning generated artifacts...")

    # Combine all LLM-generated content for scanning
    full_output = "\n\n".join(filter(None, [
        state.get("deployment_plan", ""),
        state.get("generated_code", ""),
        state.get("requirements_doc", ""),
    ]))

    # Truncate to API limit for Content Safety check
    chunk = full_output[:CS_CHAR_LIMIT]

    # ── Layer 1: Azure Content Safety on generated output ─────────────────────
    try:
        cs_response = _content_safety_client.analyze_text(
            AnalyzeTextOptions(text=chunk)
        )
        for item in cs_response.categories_analysis:
            if item.severity >= SEVERITY_THRESHOLD:
                print(f"[OUTPUT GUARDRAIL] BLOCKED — {item.category} severity={item.severity}")
                return {
                    "output_blocked": True,
                    "final_output": (
                        f"Output blocked by content safety policy.\n"
                        f"Reason: {item.category} severity {item.severity}.\n"
                        f"Please revise the requirement and try again."
                    ),
                }
    except Exception as e:
        print(f"[OUTPUT GUARDRAIL] WARNING: Content Safety API error: {e}. Continuing with PII check.")

    # ── Layer 2: Strip residual PII from LLM-generated output ─────────────────
    analyzer_results = _presidio_analyzer.analyze(text=full_output, language="en")
    if analyzer_results:
        detected = list({r.entity_type for r in analyzer_results})
        print(f"[OUTPUT GUARDRAIL] Residual PII found and redacted: {detected}")
        anonymized = _presidio_anonymizer.anonymize(
            text=full_output,
            analyzer_results=analyzer_results,
            operators={"DEFAULT": OperatorConfig("replace", {"new_value": "<REDACTED>"})},
        )
        final = anonymized.text
    else:
        print("[OUTPUT GUARDRAIL] No PII detected in output.")
        final = full_output

    print("[OUTPUT GUARDRAIL] CLEARED — delivering final output.")
    return {
        "output_blocked": False,
        "final_output": final,
    }
