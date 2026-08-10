# AI Dev Team POC — Automated Software Development Pipeline

> **Automated AI Software Development Team — Requirement to Deployment**  
> A LangGraph multi-agent pipeline that transforms a plain English software requirement into production-quality Python code, unit tests, and deployment artifacts — fully automated, safety-guarded, and observable.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Agent Roles](#agent-roles)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Setup & Installation](#setup--installation)
- [Configuration](#configuration)
- [Running the POC](#running-the-poc)
- [Viewing Outputs](#viewing-outputs)
- [Pipeline Output Files](#pipeline-output-files)
- [QC Retry Loop](#qc-retry-loop)
- [Safety & Guardrails](#safety--guardrails)
- [Observability](#observability)
- [Known Limitations](#known-limitations)
- [Production Upgrade Path](#production-upgrade-path)
- [Contributing](#contributing)

---

## Overview

This POC demonstrates that a **LangGraph multi-agent workflow** can:

| # | Capability |
|---|---|
| 1 | Accept a **natural language software requirement** as input |
| 2 | Automatically **clarify and decompose** it into structured user stories |
| 3 | Generate **production-quality Python code** with unit tests |
| 4 | Perform **automated code review** with pass/fail routing and retry loops |
| 5 | Produce a **complete deployment configuration** (Dockerfile, CI/CD pipeline) |
| 6 | Enforce **safety guardrails** at input and output boundaries |
| 7 | Emit **full observability traces** to Azure Application Insights |

### Sample Run Results (August 2026)

| Metric | Value |
|---|---|
| Total pipeline time | ~4 min 12 sec |
| QC Score | 0.84 / 1.0 PASS |
| Dev iterations | 1 (passed QC first attempt) |
| Requirements generated | 10,754 chars |
| Code generated | 18,184 chars |
| PII types redacted in output | 7 types |

---

## Architecture

```
USER INPUT (Natural Language Requirement)
         │
         ▼
┌─────────────────────────────────────────────────────────┐
│         LANGGRAPH STATEGRAPH — ORCHESTRATOR              │
│                                                          │
│  ┌──────────────┐   ┌─────────────┐   ┌─────────────┐  │
│  │   NODE 1     │   │   NODE 2    │   │   NODE 3    │  │
│  │   INPUT      │──►│  PO AGENT   │──►│  DEV AGENT  │  │
│  │  GUARDRAIL   │   │ (GPT-5-mini)│   │ (GPT-5-mini)│  │
│  └──────────────┘   └─────────────┘   └──────┬──────┘  │
│    BLOCK │ PASS                               │         │
│          │                                    ▼         │
│          │                          ┌─────────────┐     │
│          │                          │   NODE 4    │     │
│          │                          │  QC AGENT   │     │
│          │                          │ (GPT-5-mini)│     │
│          │                          └──────┬──────┘     │
│          │                   PASS        │ FAIL ❌    │
│          │                    │        (iter < 3)       │
│          │                    │             │           │
│          │                    │        ◄────┘ retry     │
│          │                    ▼                         │
│          │           ┌─────────────┐                   │
│          │           │   NODE 5    │                   │
│          │           │ DEVOPS AGENT│                   │
│          │           │ (GPT-5-mini)│                   │
│          │           └──────┬──────┘                   │
│          │                  │                          │
│          │                  ▼                          │
│          └─────────►┌─────────────┐                   │
│                     │   NODE 6    │                   │
│                     │   OUTPUT    │                   │
│                     │  GUARDRAIL  │                   │
│                     └──────┬──────┘                   │
└────────────────────────────┼─────────────────────────-┘
                             ▼
                      FINAL OUTPUT
         Code + Tests + Dockerfile + CI/CD YAML
```

### Orchestrator vs Agents

| Component | Type | Role |
|---|---|---|
| **LangGraph StateGraph** | Orchestrator | Routes between nodes, enforces retry limits, checkpoints state — pure Python, no LLM |
| **Input Guardrail** | Safety Agent | Azure Content Safety + Presidio PII — non-LLM |
| **PO Agent** | Specialist Agent | Requirements engineering — GPT-5-mini |
| **Dev Agent** | Specialist Agent | Code generation — GPT-5-mini |
| **QC Agent** | Evaluator Agent | Code review + Pydantic structured verdict — GPT-5-mini |
| **DevOps Agent** | Specialist Agent | Infrastructure + CI/CD — GPT-5-mini |
| **Output Guardrail** | Safety Agent | Azure Content Safety + Presidio PII — non-LLM |

> **Key design decision:** LangGraph replaces the need for a Supervisor LLM. Routing is deterministic Python logic — faster, cheaper, and more reliable than LLM-based orchestration.

---

## Agent Roles

### Node 1 — Input Guardrail
- **Azure Content Safety** — blocks Hate/Violence/Sexual/SelfHarm content (severity ≥ 4)
- **Microsoft Presidio** — detects and redacts 30+ PII types (email, SSN, phone, credit card, IP address, etc.)
- Routes to `blocked` terminal node if unsafe, otherwise forwards `sanitized_input` to PO Agent

### Node 2 — PO Agent (Product Owner)
- **Model:** GPT-5-mini | **reasoning_effort:** medium
- Transforms sanitized requirement into structured Markdown specification
- Produces: Functional requirements, NFRs, Gherkin user stories, acceptance criteria, technical constraints

### Node 3 — Dev Agent (Developer)
- **Model:** GPT-5-mini | **reasoning_effort:** medium (with high→medium retry ladder)
- Generates production-quality Python code from PO requirements
- On QC retry: receives full `qc_feedback` + `qc_issues` and self-corrects
- Produces: Type-hinted Python implementation + pytest unit tests + implementation notes

### Node 4 — QC Agent (Quality Control)
- **Model:** GPT-5-mini | **reasoning_effort:** high | **Output:** Pydantic `QCVerdict`
- Reviews code against requirements — schema enforced at OpenAI API level via `with_structured_output()`
- **PASS threshold:** score ≥ 0.75
- Routes: PASS → DevOps | FAIL + iter<3 → Dev Agent | FAIL + iter≥3 → Force Deploy

### Node 5 — DevOps Agent
- **Model:** GPT-5-mini | **reasoning_effort:** high
- Generates complete deployment infrastructure for QC-approved code
- Produces: Multi-stage Dockerfile, GitHub Actions CI/CD YAML, Azure Container Apps manifest

### Node 6 — Output Guardrail
- Mirrors Node 1 — re-scans all LLM-generated artifacts
- Strips any residual PII that GPT-5-mini may have introduced (e.g. `0.0.0.0` flagged as IP)
- Delivers `final_output` only if all checks pass

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Workflow Engine** | LangGraph `StateGraph` >= 1.2.7 |
| **LLM** | Azure OpenAI GPT-5-mini (2025-08-07) |
| **API Version** | Azure OpenAI `2025-04-01-preview` |
| **Content Moderation** | Azure AI Content Safety |
| **PII Detection** | Microsoft Presidio + spaCy `en_core_web_lg` |
| **Structured Output** | Pydantic v2 + `with_structured_output()` |
| **Checkpointing (POC)** | LangGraph `InMemorySaver` |
| **Checkpointing (Prod)** | LangGraph `PostgresSaver` |
| **Observability** | OpenTelemetry → Azure Application Insights |
| **Auth** | Azure SDK `DefaultAzureCredential` |
| **Language** | Python 3.14 |

---

## Project Structure

```
ai-dev-team-poc/
├── 📁 graph/
│   ├── 📁 nodes/
│   │   ├── input_guardrail.py   # Node 1: Content Safety + Presidio
│   │   ├── po_agent.py          # Node 2: Requirements generation
│   │   ├── dev_agent.py         # Node 3: Code generation + retry logic
│   │   ├── qc_agent.py          # Node 4: Pydantic structured QC review
│   │   ├── devops_agent.py      # Node 5: Deployment artifacts
│   │   └── output_guardrail.py  # Node 6: Output safety scan
│   ├── state.py                 # Shared DevTeamState TypedDict
│   └── graph_builder.py         # StateGraph + conditional routing
├── 📁 models/
│   └── qc_output.py             # QCVerdict Pydantic schema
├── 📁 checkpointing/
│   └── saver.py                 # InMemorySaver / PostgresSaver factory
├── 📁 tracing/
│   └── otel_setup.py            # OpenTelemetry → Azure Monitor
├── 📁 tests/
│   ├── test_nodes.py            # Unit tests (mocked Azure SDK)
│   └── test_graph.py            # Integration tests
├── 📁 outputs/                     # Generated pipeline outputs (gitignored)
├── main.py                      # Entry point
├── view_outputs.py              # Output viewer + file saver
├── test_connections.py          # Azure connection validator
├── test_nodes_isolated.py       # Node isolation tests
├── requirements.txt
├── .env                         # Secrets — NEVER commit
└── .env.example
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.10+ | Tested on 3.14.6 |
| Azure Subscription | Active | With Azure OpenAI access |
| Azure OpenAI | GPT-5-mini deployed | Or any current GA model |
| Azure Content Safety | Resource created | East US / West Europe / SE Asia |
| Azure AI Foundry | Project created | For tracing (optional) |
| VS Code | Latest | Recommended IDE |

---

## Setup & Installation

### 1. Clone the Repository

```bash
git clone https://github.com/<your-username>/ai-dev-team-poc.git
cd ai-dev-team-poc
```

### 2. Create Virtual Environment

```bash
# Create venv
python -m venv .venv

# Activate — Windows PowerShell
.\.venv\Scripts\Activate.ps1

# Activate — macOS/Linux
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt

# Download spaCy NLP model (required by Presidio — ~750MB, one-time)
python -m spacy download en_core_web_lg
```

### 4. Install OpenTelemetry Tracing (Optional)

```bash
# Option A — Microsoft native (recommended for Azure AI Foundry)
pip install "langchain-azure-ai[opentelemetry]" azure-identity

# Option B — Traceloop / OpenLLMetry
pip install opentelemetry-instrumentation-langchain
```

---

## Configuration

### 1. Copy the example env file

```bash
cp .env.example .env
```

### 2. Fill in your Azure credentials

```bash
# .env

# ── Azure OpenAI ──────────────────────────────────────────
AZURE_OPENAI_ENDPOINT=https://<your-resource>.openai.azure.com/
AZURE_OPENAI_API_KEY=<your-key>
AZURE_OPENAI_DEPLOYMENT=gpt-5-mini          # Your exact deployment name
AZURE_OPENAI_API_VERSION=2025-04-01-preview

# ── Azure Content Safety ──────────────────────────────────
CONTENT_SAFETY_ENDPOINT=https://<your-resource>.cognitiveservices.azure.com/
CONTENT_SAFETY_KEY=<your-key>

# ── Azure AI Foundry Tracing (optional) ───────────────────
APPLICATIONINSIGHTS_CONNECTION_STRING=InstrumentationKey=<key>;IngestionEndpoint=...

# ── POC Settings ──────────────────────────────────────────
CHECKPOINTER_MODE=memory    # "memory" for POC, "postgres" for production
OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true
```

> **Never commit `.env` to Git.** It is already in `.gitignore`.

### 3. Find your Azure values

| Value | Where to find it |
|---|---|
| OpenAI endpoint + key | `portal.azure.com` → Your OpenAI resource → Keys and Endpoint |
| Deployment name | `ai.azure.com` → Models + Endpoints → Deployment name column |
| Content Safety endpoint + key | `portal.azure.com` → Content Safety resource → Keys and Endpoint |
| App Insights connection string | `ai.azure.com` → Your Project → Tracing |

---

## Running the POC

### Step 1 — Validate Azure Connections

```bash
python test_connections.py
```

Expected output:
```
Environment variables: All 5 required vars set
LangGraph: StateGraph + InMemorySaver ready
Pydantic QCVerdict: Schema valid
Azure OpenAI (gpt-5-mini): CONNECTION OK
Azure Content Safety: Connected — 4 categories checked
Presidio PII: Detected 2 entities
All 6/6 checks passed!
```

### Step 2 — Test Each Node in Isolation

```bash
python test_nodes_isolated.py
```

### Step 3 — Run the Full Pipeline

```bash
python main.py
```

### Step 4 — Run with a Custom Requirement

```bash
python main.py "Build a REST API for user authentication with JWT tokens and PostgreSQL"
```

### Step 5 — View All Outputs

```bash
python view_outputs.py
```

---

## Viewing Outputs

### Option A — Output Files (Recommended)

After running `view_outputs.py`, all node outputs are saved to `/outputs/`:

```
outputs/
├── 00_debug_state.json        ← Full pipeline state (all fields)
├── 01_input_guardrail.txt     ← Sanitized input + block status
├── 02_po_requirements.md      ← Full requirements document
├── 02_po_user_stories.txt     ← Extracted user stories
├── 03_dev_code.md             ← Generated Python code + tests  ← OPEN THIS
├── 04_qc_verdict.txt          ← QC score, feedback, issues
├── 05_devops_plan.md          ← Full deployment plan
├── 05_devops_pipeline.yml     ← GitHub Actions CI/CD YAML      ← OPEN THIS
└── 06_final_output.md         ← Final safety-cleared output
```

> In VS Code: Right-click any `.md` file → **"Open Preview"** for rendered view with syntax highlighting.

### Option B — VS Code Debugger

1. Set a breakpoint at the end of `main.py`
2. Press `F5` to run in debug mode
3. In Debug Console (`Ctrl+Shift+Y`):

```python
result['requirements_doc']   # PO Agent output
result['generated_code']     # Dev Agent code
result['qc_score']           # QC verdict
result['deployment_plan']    # DevOps artifacts
result['final_output']       # Final cleared output
```

---

## Pipeline Output Files

| File | Node | Content |
|---|---|---|
| `02_po_requirements.md` | PO Agent | Functional requirements, NFRs, user stories, acceptance criteria |
| `03_dev_code.md` | Dev Agent | Python implementation + pytest unit tests |
| `04_qc_verdict.txt` | QC Agent | Pass/fail verdict, score, issues list, feedback |
| `05_devops_plan.md` | DevOps Agent | Dockerfile, CI/CD YAML, ACA manifest, deployment notes |
| `06_final_output.md` | Output Guardrail | Safety-cleared final deliverable |

---

## QC Retry Loop

The QC Agent implements an **evaluator-optimizer pattern**:

```
Dev Agent (iteration 1)
      │
      ▼
QC Agent → FAIL (score 0.61)
      │
      ▼ (iteration < 3 → retry)
Dev Agent (iteration 2) ← receives qc_feedback + qc_issues
      │
      ▼
QC Agent → PASS (score 0.79)
      │
      ▼
DevOps Agent
```

| Iteration | Behavior |
|---|---|
| 1 | Dev Agent generates initial code |
| 2 | Dev Agent receives QC feedback, revises |
| 3 | Dev Agent receives QC feedback, final attempt |
| > 3 | `force_deploy` node — best-effort output with warning |

---

## Safety & Guardrails

### Input Guardrail (Node 1)

| Check | Threshold | Action |
|---|---|---|
| Hate content | Severity ≥ 4 | BLOCK |
| Violence | Severity ≥ 4 | BLOCK |
| Self-Harm | Severity ≥ 2 | BLOCK |
| Sexual content | Severity ≥ 4 | BLOCK |
| PII (email, SSN, phone, CC, IP) | Any detection | REDACT |

### Output Guardrail (Node 6)

Mirrors Node 1 — re-scans all LLM-generated artifacts. Common redactions in generated code:
- `0.0.0.0` in Dockerfile → flagged as IP_ADDRESS → `<REDACTED>`
- API endpoint URLs → flagged as URL → `<REDACTED>`
- Variable names like `user` → flagged as PERSON → `<REDACTED>`

---

## Observability

### Azure AI Foundry Tracing

Once `APPLICATIONINSIGHTS_CONNECTION_STRING` is set:

```
ai.azure.com → Your Project → Tracing
```

Spans emitted per pipeline run:
```
📡 Trace: AI-Dev-Team-POC
├── invoke_agent: input_guardrail     [~2s]
├── invoke_agent: po_agent            [~34s]
│   └── chat: gpt-5-mini             [tokens: 450 in / 2,800 out]
├── invoke_agent: dev_agent           [~134s]
│   └── chat: gpt-5-mini             [tokens: 1,200 in / 4,600 out]
├── invoke_agent: qc_agent            [~24s]
│   └── chat: gpt-5-mini (structured)[tokens: 2,650 in / 390 out]
├── invoke_agent: devops_agent        [~49s]
│   └── chat: gpt-5-mini             [tokens: 2,900 in / 3,200 out]
└── invoke_agent: output_guardrail    [~3s]
```

### Useful Kusto Queries (Application Insights → Logs)

```kusto
// View all pipeline runs
traces
| where timestamp > ago(1h)
| where message contains "AGENT" or message contains "GUARDRAIL"
| project timestamp, message
| order by timestamp asc

// Track token usage per node
dependencies
| where timestamp > ago(1h)
| where type == "LLM"
| project timestamp, name,
    input_tokens  = customDimensions["gen_ai.usage.input_tokens"],
    output_tokens = customDimensions["gen_ai.usage.output_tokens"]
```

---

## Known Limitations

| Limitation | Detail | Workaround |
|---|---|---|
| `gpt-5-mini` empty response | `reasoning_effort=high` consumes all tokens, leaving 0 for output | Retry ladder: high → medium → low |
| `temperature` not supported | GPT-5 reasoning models reject `temperature` parameter | Use `reasoning_effort` instead |
| `max_tokens` not supported | GPT-5 reasoning models reject `max_tokens` | Use `max_completion_tokens` |
| Presidio loads twice | Both guardrail nodes initialize `AnalyzerEngine` at module level | Expected — cosmetic only |
| OTel warning | `opentelemetry.instrumentation.langchain` not installed | `pip install opentelemetry-instrumentation-langchain` |
| Pydantic serialization warning | LangChain internal issue with `with_structured_output()` | Cosmetic only — verdict is correct |
| State lost on restart | `InMemorySaver` is RAM-only | Switch to `PostgresSaver` for production |

---

## Production Upgrade Path

| POC Component | Production Upgrade | Priority |
|---|---|---|
| `InMemorySaver` | `PostgresSaver` (Azure Database for PostgreSQL) | High |
| `python main.py` | FastAPI REST endpoint `POST /api/pipeline/run` | High |
| `.env` secrets | Azure Key Vault + Managed Identity | High |
| Auto-deploy artifacts | `interrupt_before=["devops_agent"]` + human approval | Medium |
| Single `gpt-5-mini` | `gpt-5.3-codex` for Dev Agent | Medium |
| Sync `graph.invoke()` | Async `graph.ainvoke()` for concurrency | Medium |
| `sampling_ratio=1.0` | Reduce to `0.1` in production | Low |
| `enable_content_recording=True` | Set to `False` in production (PII risk) | High |

---

## Running Tests

```bash
# Unit tests (mocked — no Azure calls)
pytest tests/ -v

# Node isolation tests (real Azure calls)
python test_nodes_isolated.py

# Connection validation
python test_connections.py
```

---

## Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/your-feature`
3. Commit your changes: `git commit -m "feat: add your feature"`
4. Push to the branch: `git push origin feature/your-feature`
5. Open a Pull Request

---

## Author

**Ravi Kumar**  
Architect I — Insight  
Ravi.Kumar2@insight.com  

---

## License

This project is for internal POC purposes at Insight.  
© 2026 Insight Direct USA, Inc. All rights reserved.

---

*Built using LangGraph + Azure OpenAI GPT-5-mini + Azure AI Foundry*
