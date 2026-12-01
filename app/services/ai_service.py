import os
import json
import re
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

VALID_SEVERITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}


def _normalize_analysis(data: dict, service_name: str) -> dict:
    """Ensure AI output conforms to the expected RCA schema."""
    severity = str(data.get("severity", "HIGH")).strip().upper()
    if severity not in VALID_SEVERITIES:
        severity = "HIGH"

    return {
        "root_cause": str(data.get("root_cause") or "Unknown runtime failure").strip(),
        "affected_component": str(data.get("affected_component") or service_name).strip(),
        "severity": severity,
        "suggested_fix": str(
            data.get("suggested_fix") or "Inspect service logs and verify recent configuration changes."
        ).strip(),
    }


def _heuristic_fallback(service_name: str, message: str, stack_trace: str, reason: str) -> dict:
    """Deterministic fallback RCA when Groq API is unavailable or unconfigured."""
    combined = f"{message}\n{stack_trace}".lower()

    if "timeout" in combined or "unreachable" in combined or "timed out" in combined:
        return {
            "root_cause": f"Downstream network or dependency timeout in {service_name} ({reason}).",
            "affected_component": service_name,
            "severity": "HIGH",
            "suggested_fix": "Verify upstream availability, configure bounded retries with exponential backoff, and increase socket timeout thresholds.",
        }
    if "pool" in combined or "operationalerror" in combined or "connection" in combined:
        return {
            "root_cause": f"Database or connection pool exhaustion detected in {service_name} ({reason}).",
            "affected_component": f"{service_name} / database-pool",
            "severity": "CRITICAL",
            "suggested_fix": "Increase max pool size, audit unclosed DB sessions, and enable connection health pre-ping.",
        }
    if "keyerror" in combined or "jwt" in combined or "auth" in combined or "unauthorized" in combined:
        return {
            "root_cause": f"Authentication or missing payload key failure in {service_name} ({reason}).",
            "affected_component": f"{service_name} / auth-middleware",
            "severity": "HIGH",
            "suggested_fix": "Validate required headers/claims early and return a structured 401/400 response before dereferencing keys.",
        }

    return {
        "root_cause": f"Unhandled runtime exception in {service_name} ({reason}).",
        "affected_component": service_name,
        "severity": "HIGH",
        "suggested_fix": "Inspect the full stack trace, add defensive error handling, and verify environment configuration.",
    }


def analyze_stack_trace(service_name: str, message: str, stack_trace: str) -> dict:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        print(" [AI ERROR]: GROQ_API_KEY is missing from environment variables.")
        return _heuristic_fallback(service_name, message, stack_trace, "GROQ_API_KEY missing")

    model_name = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip() or "openai/gpt-oss-120b"
    client = Groq(api_key=api_key, timeout=15.0)

    prompt = f"""You are an automated Site Reliability Engineer (SRE).
Analyze this system crash and output ONLY valid JSON.
Do not wrap in markdown tags or backticks.

Expected JSON format:
{{
  "root_cause": "1-sentence explanation of failure",
  "affected_component": "Component or library name",
  "severity": "CRITICAL | HIGH | MEDIUM | LOW",
  "suggested_fix": "Specific technical remediation steps"
}}

Service: {service_name}
Error: {message}
Stack Trace:
{stack_trace}
"""

    try:
        completion = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": "You return strictly valid JSON objects only."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        raw_text = (completion.choices[0].message.content or "").strip()

        clean_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        clean_text = re.sub(r"\s*```$", "", clean_text).strip()

        parsed = json.loads(clean_text)
        if not isinstance(parsed, dict):
            raise ValueError("Groq response was not a JSON object")
        return _normalize_analysis(parsed, service_name)

    except Exception as exc:
        print(f"[AI ERROR in ai_service.py]: {repr(exc)}")
        return _heuristic_fallback(service_name, message, stack_trace, f"LLM fallback: {str(exc)[:80]}")
