"""
test_connections.py
Quick validation script — run this FIRST to verify all Azure connections
before running the full POC pipeline.

Usage:
    python test_connections.py
"""
import os
import sys
from dotenv import load_dotenv

load_dotenv()

PASS_MARK = "✅"
FAIL_MARK = "❌"
results = []


def test_azure_openai():
    """Test Azure OpenAI gpt-5-mini connection."""
    try:
        from langchain_openai import AzureChatOpenAI
        llm = AzureChatOpenAI(
            azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
            azure_deployment=os.environ["AZURE_OPENAI_DEPLOYMENT"],
            openai_api_version=os.environ["AZURE_OPENAI_API_VERSION"],
            #temperature=0,
            max_tokens=20,
        )
        response = llm.invoke("Reply with exactly: CONNECTION OK")
        print(f"{PASS_MARK} Azure OpenAI (gpt-5-mini): {response.content.strip()}")
        results.append(True)
    except Exception as e:
        print(f"{FAIL_MARK} Azure OpenAI: {e}")
        results.append(False)


def test_content_safety():
    """Test Azure Content Safety connection."""
    try:
        from azure.ai.contentsafety import ContentSafetyClient
        from azure.ai.contentsafety.models import AnalyzeTextOptions
        from azure.core.credentials import AzureKeyCredential
        client = ContentSafetyClient(
            endpoint=os.environ["CONTENT_SAFETY_ENDPOINT"],
            credential=AzureKeyCredential(os.environ["CONTENT_SAFETY_KEY"])
        )
        result = client.analyze_text(AnalyzeTextOptions(text="Hello world, this is a test."))
        cats = len(result.categories_analysis)
        print(f"{PASS_MARK} Azure Content Safety: Connected — {cats} categories checked")
        results.append(True)
    except Exception as e:
        print(f"{FAIL_MARK} Azure Content Safety: {e}")
        results.append(False)


def test_presidio():
    """Test Microsoft Presidio PII detection."""
    try:
        from presidio_analyzer import AnalyzerEngine
        from presidio_anonymizer import AnonymizerEngine
        analyzer = AnalyzerEngine()
        anonymizer = AnonymizerEngine()
        test_text = "My email is test@example.com and my phone is 555-123-4567"
        found = analyzer.analyze(text=test_text, language="en")
        print(f"{PASS_MARK} Presidio PII: Detected {len(found)} entities — {[r.entity_type for r in found]}")
        results.append(True)
    except Exception as e:
        print(f"{FAIL_MARK} Presidio: {e} — Did you run: python -m spacy download en_core_web_lg?")
        results.append(False)


def test_langgraph():
    """Test LangGraph StateGraph import."""
    try:
        from langgraph.graph import StateGraph, START, END
        from langgraph.checkpoint.memory import InMemorySaver
        checkpointer = InMemorySaver()
        print(f"{PASS_MARK} LangGraph: StateGraph + InMemorySaver ready")
        results.append(True)
    except Exception as e:
        print(f"{FAIL_MARK} LangGraph: {e}")
        results.append(False)


def test_pydantic():
    """Test Pydantic structured output model."""
    try:
        from models.qc_output import QCVerdict
        v = QCVerdict(
            verdict="PASS", score=0.9, issues=[],
            feedback="Test OK", security_concerns=[],
            test_coverage_notes="Good"
        )
        print(f"{PASS_MARK} Pydantic QCVerdict: Schema valid — verdict={v.verdict}, score={v.score}")
        results.append(True)
    except Exception as e:
        print(f"{FAIL_MARK} Pydantic: {e}")
        results.append(False)


def test_env_vars():
    """Check all required environment variables are set."""
    required = [
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT",
        "AZURE_OPENAI_API_VERSION",
        "CONTENT_SAFETY_ENDPOINT",
        "CONTENT_SAFETY_KEY",
    ]
    optional = ["APPLICATIONINSIGHTS_CONNECTION_STRING"]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        print(f"{FAIL_MARK} Missing required env vars: {missing}")
        results.append(False)
    else:
        print(f"{PASS_MARK} Environment variables: All {len(required)} required vars set")
        for opt in optional:
            val = os.environ.get(opt)
            status = PASS_MARK if val else "⚠️ "
            label = "set" if val else "NOT SET (tracing disabled)"
            print(f"  {status} {opt}: {label}")
        results.append(True)


if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("AI DEV TEAM POC — Connection Validation")
    print("=" * 60 + "\n")

    test_env_vars()
    test_langgraph()
    test_pydantic()
    test_azure_openai()
    test_content_safety()
    test_presidio()

    print("\n" + "=" * 60)
    passed = sum(results)
    total = len(results)
    if passed == total:
        print(f"🎉 All {total}/{total} checks passed! Ready to run: python main.py")
    else:
        print(f"⚠️  {passed}/{total} checks passed. Fix the {FAIL_MARK} items above before running.")
        sys.exit(1)
    print("=" * 60 + "\n")
