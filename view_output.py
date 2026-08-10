"""
view_outputs.py
Runs the full pipeline and saves every node output as a separate file.
Also prints a clean readable summary to the terminal.

Usage:
    python view_outputs.py
    
Outputs saved to /outputs/ folder:
    01_input_guardrail.txt
    02_po_agent_requirements.md
    02_po_agent_user_stories.txt
    03_dev_agent_code.md
    04_qc_agent_verdict.txt
    05_devops_agent_plan.md
    05_devops_agent_pipeline.yml
    06_final_output.md
    00_full_state_debug.json
"""
import os
import json
import uuid
from dotenv import load_dotenv
load_dotenv()

OUTPUT_DIR = "outputs"
os.makedirs(OUTPUT_DIR, exist_ok=True)

DEFAULT_REQUIREMENT = """
Build a REST API in Python using FastAPI that manages a simple Todo List application.
- CRUD operations: Create, Read, Update, Delete todo items
- Each todo: id, title, description, completed (bool), created_at timestamp
- SQLite database for persistence using SQLAlchemy ORM
- Input validation using Pydantic models
- Proper HTTP status codes (200, 201, 404, 422)
- Health check endpoint at GET /health
"""

# ── Helpers ───────────────────────────────────────────────────────────────────

def divider(title: str, char: str = "=", width: int = 60):
    print(f"\n{char*width}")
    print(f"  {title}")
    print(f"{char*width}")

def save_file(filename: str, content: str) -> str:
    path = os.path.join(OUTPUT_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content or "")
    size = len((content or "").encode("utf-8"))
    print(f"   Saved: outputs/{filename}  ({size:,} bytes)")
    return path

def preview(text: str, chars: int = 600) -> str:
    if not text:
        return "(empty)"
    text = text.strip()
    return text[:chars] + (f"\n   ... [{len(text)-chars:,} more chars — see file]" if len(text) > chars else "")

# ── Save all node outputs ─────────────────────────────────────────────────────

def save_all_outputs(state: dict):
    divider("SAVING ALL NODE OUTPUTS TO /outputs/")

    # Node 1 — Input Guardrail
    save_file("01_input_guardrail.txt",
        f"BLOCKED : {state.get('guardrail_blocked')}\n"
        f"REASON  : {state.get('guardrail_reason') or 'None — input was safe'}\n\n"
        f"SANITIZED INPUT:\n{state.get('sanitized_input','')}"
    )

    # Node 2 — PO Agent
    save_file("02_po_requirements.md",   state.get("requirements_doc", ""))
    save_file("02_po_user_stories.txt",
        "\n".join(f"{i+1}. {s}" for i, s in enumerate(state.get("user_stories") or []))
    )

    # Node 3 — Dev Agent
    save_file("03_dev_code.md", state.get("generated_code", ""))

    # Node 4 — QC Agent
    save_file("04_qc_verdict.txt",
        f"VERDICT : {'PASS' if state.get('qc_passed') else 'FAIL'}\n"
        f"SCORE   : {state.get('qc_score', 0):.2f} / 1.0\n\n"
        f"FEEDBACK:\n{state.get('qc_feedback','')}\n\n"
        f"ISSUES ({len(state.get('qc_issues') or [])}):\n"
        + "\n".join(f"  - {i}" for i in (state.get("qc_issues") or []))
    )

    # Node 5 — DevOps Agent
    save_file("05_devops_plan.md",     state.get("deployment_plan", ""))
    save_file("05_devops_pipeline.yml", state.get("pipeline_yaml", ""))

    # Node 6 — Final Output
    save_file("06_final_output.md", state.get("final_output", ""))

    # Full debug state as JSON
    debug = {k: v for k, v in state.items()
             if k != "messages" and isinstance(v, (str, int, float, bool, list, type(None)))}
    save_file("00_debug_state.json", json.dumps(debug, indent=2, default=str))

# ── Display all outputs in terminal ──────────────────────────────────────────

def display_all_outputs(state: dict):
    divider("NODE-BY-NODE OUTPUT VIEWER")

    # ── Node 1 ────────────────────────────────────────────────────────────────
    divider("NODE 1 — INPUT GUARDRAIL", "-")
    print(f"  Status   : {'🚫 BLOCKED' if state.get('guardrail_blocked') else '✅ PASSED'}")
    print(f"  Reason   : {state.get('guardrail_reason') or 'None — input was safe'}")
    print(f"\n  Sanitized Input:")
    print(f"  {preview(state.get('sanitized_input',''), 300)}")

    # ── Node 2 ────────────────────────────────────────────────────────────────
    divider("NODE 2 — PO AGENT: REQUIREMENTS DOCUMENT", "-")
    print(f"  Length   : {len(state.get('requirements_doc','')):,} chars")
    print(f"  Stories  : {len(state.get('user_stories') or [])} extracted")
    print(f"\n  Requirements Preview:")
    print(f"  {preview(state.get('requirements_doc',''), 600)}")
    stories = state.get("user_stories") or []
    if stories:
        print(f"\n  User Stories:")
        for i, s in enumerate(stories[:5], 1):
            print(f"    {i}. {s}")

    # ── Node 3 ────────────────────────────────────────────────────────────────
    divider("NODE 3 — DEV AGENT: GENERATED CODE", "-")
    code = state.get("generated_code", "")
    print(f"  Length     : {len(code):,} chars")
    print(f"  Iterations : {state.get('dev_iteration', 0)}")
    print(f"\n  Code Preview (first 600 chars):")
    print(f"  {preview(code, 600)}")
    print(f"\n  📄 Full code → outputs/03_dev_code.md")

    # ── Node 4 ────────────────────────────────────────────────────────────────
    divider("NODE 4 — QC AGENT: VERDICT", "-")
    verdict = "✅ PASS" if state.get("qc_passed") else "❌ FAIL"
    print(f"  Verdict  : {verdict}")
    print(f"  Score    : {state.get('qc_score', 0):.2f} / 1.0  (threshold: 0.75)")
    print(f"\n  Feedback:")
    print(f"  {preview(state.get('qc_feedback',''), 400)}")
    issues = state.get("qc_issues") or []
    if issues:
        print(f"\n  Issues Found ({len(issues)}):")
        for issue in issues[:5]:
            print(f"   {issue}")

    # ── Node 5 ────────────────────────────────────────────────────────────────
    divider("NODE 5 — DEVOPS AGENT: DEPLOYMENT ARTIFACTS", "-")
    plan = state.get("deployment_plan", "")
    yaml = state.get("pipeline_yaml", "")
    print(f"  Plan length : {len(plan):,} chars")
    print(f"  YAML length : {len(yaml):,} chars")
    print(f"\n  Deployment Plan Preview:")
    print(f"  {preview(plan, 500)}")
    print(f"\n  📄 Full plan → outputs/05_devops_plan.md")
    print(f"  📄 CI/CD YAML → outputs/05_devops_pipeline.yml")

    # ── Node 6 ────────────────────────────────────────────────────────────────
    divider("NODE 6 — FINAL OUTPUT (GUARDRAIL CLEARED)", "-")
    final = state.get("final_output", "")
    print(f"  Blocked : {state.get('output_blocked', False)}")
    print(f"  Length  : {len(final):,} chars")
    print(f"\n  Final Output Preview:")
    print(f"  {preview(final, 500)}")
    print(f"\n  📄 Full output → outputs/06_final_output.md")

    divider("ALL OUTPUTS SAVED TO /outputs/ FOLDER")
    print("""
  outputs/
  ├── 00_debug_state.json        ← Full pipeline state (all fields)
  ├── 01_input_guardrail.txt     ← Sanitized input + block status
  ├── 02_po_requirements.md      ← Full requirements document
  ├── 02_po_user_stories.txt     ← Extracted user stories list
  ├── 03_dev_code.md             ← Generated Python code + tests
  ├── 04_qc_verdict.txt          ← QC score, feedback, issues
  ├── 05_devops_plan.md          ← Full deployment plan
  ├── 05_devops_pipeline.yml     ← GitHub Actions CI/CD YAML
  └── 06_final_output.md         ← Final safety-cleared output
    """)

# ── Main ──────────────────────────────────────────────────────────────────────

def run_and_view(requirement: str = None):
    from tracing.otel_setup import configure_tracing
    from checkpointing.saver import get_checkpointer
    from graph.graph_builder import build_graph

    configure_tracing()
    checkpointer = get_checkpointer("memory")
    graph = build_graph(checkpointer=checkpointer)

    req = (requirement or DEFAULT_REQUIREMENT).strip()
    thread_id = str(uuid.uuid4())

    initial_state = {
        "raw_input": req, "sanitized_input": "", "guardrail_blocked": False,
        "guardrail_reason": None, "requirements_doc": None, "user_stories": None,
        "generated_code": None, "dev_iteration": 0, "qc_passed": None,
        "qc_score": None, "qc_feedback": None, "qc_issues": None,
        "deployment_plan": None, "pipeline_yaml": None, "final_output": None,
        "output_blocked": False, "messages": [],
    }

    divider("AI DEV TEAM POC — Running Pipeline")
    print(f"  Requirement: {req[:80]}...")

    # Stream for live progress
    for event in graph.stream(initial_state, {"configurable": {"thread_id": thread_id}},
                               stream_mode="updates"):
        for node_name, node_output in event.items():
            status_map = {
                "input_guardrail":  f"Blocked={node_output.get('guardrail_blocked')}",
                "po_agent":         f"Doc={len(node_output.get('requirements_doc',''))}chars",
                "dev_agent":        f"Code={len(node_output.get('generated_code',''))}chars",
                "qc_agent":         f"Score={node_output.get('qc_score',0):.2f} {'PASS' if node_output.get('qc_passed') else 'FAIL'}",
                "devops_agent":     f"Plan={len(node_output.get('deployment_plan',''))}chars",
                "output_guardrail": f"Blocked={node_output.get('output_blocked')}",
            }
            print(f" [{node_name}] {status_map.get(node_name, 'done')}")

    # Re-invoke to get final complete state
    final_state = graph.invoke(
        initial_state,
        {"configurable": {"thread_id": str(uuid.uuid4())}}
    )

    save_all_outputs(final_state)
    display_all_outputs(final_state)
    return final_state


if __name__ == "__main__":
    import sys
    req = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else None
    run_and_view(req)
