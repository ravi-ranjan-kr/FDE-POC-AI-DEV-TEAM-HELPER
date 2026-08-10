"""
tracing/otel_setup.py
OpenTelemetry tracing configuration → Azure AI Foundry / Application Insights.

Automatically instruments LangGraph nodes and GPT-4o calls:
  - invoke_agent span: emitted per LangGraph node execution
  - chat span: emitted per GPT-4o API call (with token counts)
  - All spans correlated by thread_id (gen_ai.conversation.id)

Traces visible in: Azure AI Foundry Portal → Tracing tab
"""
import os
import logging

logger = logging.getLogger(__name__)


def configure_tracing() -> bool:
    """
    Configures OpenTelemetry tracing to Azure Application Insights.
    Must be called ONCE at application startup before graph invocation.

    Returns:
        True if tracing configured successfully, False if skipped.

    Span attributes captured automatically:
        gen_ai.agent.name       → node name (e.g., "qc_agent")
        gen_ai.request.model    → "gpt-4o"
        gen_ai.usage.input_tokens  → token count per LLM call
        gen_ai.usage.output_tokens → token count per response
        gen_ai.conversation.id  → thread_id for session correlation
    """
    connection_string = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING")

    if not connection_string:
        logger.warning(
            "[TRACING] APPLICATIONINSIGHTS_CONNECTION_STRING not set. "
            "Tracing disabled — set this in .env to enable Azure AI Foundry tracing."
        )
        return False

    try:
        from azure.monitor.opentelemetry import configure_azure_monitor
        from opentelemetry.instrumentation.langchain import LangchainInstrumentor

        # Configure Azure Monitor exporter
        configure_azure_monitor(
            connection_string=connection_string,
            enable_live_metrics=False,  # Disable for POC (reduces noise)
        )

        # Auto-instrument LangChain / LangGraph
        LangchainInstrumentor().instrument()

        logger.info("[TRACING] OpenTelemetry configured → Azure AI Foundry")
        logger.info("[TRACING] View traces at: Azure AI Foundry Portal → Tracing")
        return True

    except ImportError as e:
        logger.warning(
            f"[TRACING] Import error: {e}. "
            "Ensure azure-monitor-opentelemetry is installed."
        )
        return False
    except Exception as e:
        logger.error(f"[TRACING] Failed to configure tracing: {e}")
        return False
