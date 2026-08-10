"""
graph/nodes/devops_agent.py
Node 5: DevOps Agent

Generates complete deployment artifacts for QC-approved code:
  - Dockerfile (multi-stage, production-ready)
  - GitHub Actions CI/CD pipeline YAML
  - Azure Container Apps deployment manifest
  - Environment variable and secret management guidance

"""
import os
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from graph.state import DevTeamState

_llm = AzureChatOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
    openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    max_completion_tokens=8192,   # Larger budget — reasoning tokens eat into this
    reasoning_effort="medium"  # Replaces temperature=0.3
)

DEVOPS_SYSTEM_PROMPT = """You are a Senior DevOps and Platform Engineer specializing in Azure.

Given QC-approved Python application code, generate ALL of the following:

1. DOCKERFILE
   - Multi-stage build (builder + runtime stages)
   - Non-root user for security
   - Minimal base image (python:3.11-slim)
   - Health check instruction
   - No hardcoded secrets

2. GITHUB ACTIONS CI/CD PIPELINE (.github/workflows/deploy.yml)
   - Trigger on push to main branch
   - Stages: lint → test → build → push to ACR → deploy to Azure Container Apps
   - Use GitHub Secrets for credentials (never hardcode)
   - Include test coverage reporting

3. AZURE CONTAINER APPS MANIFEST
   - Resource limits (CPU + memory)
   - Environment variable references (Azure Key Vault)
   - Ingress configuration
   - Scaling rules

4. DEPLOYMENT NOTES
   - Required Azure resources
   - Secret management approach (Azure Key Vault)
   - Monitoring recommendations

Follow 12-factor app principles. Output all artifacts in labeled Markdown code blocks."""


def devops_agent_node(state: DevTeamState) -> dict:
    """
    Node 5: DevOps Agent.

    Args:
        state: Pipeline state with generated_code (QC-approved) and requirements_doc

    Returns:
        dict with deployment_plan and pipeline_yaml
    """
    print("[DEVOPS AGENT] Generating deployment artifacts...")

    messages = [
        SystemMessage(content=DEVOPS_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"## QC-Approved Application Code\n\n{state['generated_code']}\n\n"
                f"---\n\n"
                f"## Requirements Context\n\n{state['requirements_doc']}"
            )
        ),
    ]

    response = _llm.invoke(messages)
    content = response.content

    # Extract GitHub Actions YAML from the response
    pipeline_yaml = ""
    if "```yaml" in content:
        start = content.find("```yaml") + 7
        end = content.find("```", start)
        if end > start:
            pipeline_yaml = content[start:end].strip()

    print("[DEVOPS AGENT] Deployment artifacts generated.")

    return {
        "deployment_plan": content,
        "pipeline_yaml": pipeline_yaml,
        "messages": [response],
    }
