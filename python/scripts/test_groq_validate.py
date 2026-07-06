#!/usr/bin/env python3
"""Reproduce WF-02 Groq Information Extractor validation for debug."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "samples" / "maricopa_sample_leads.json"
LOG_PATHS = (
    ROOT / "debug-82dbfd.log",
    Path("/data/project/debug-82dbfd.log"),
)

EXPECTED_KEYS = {
    "is_valid_lead": bool,
    "property_type_normalized": str,
    "clean_owner_name": str,
    "reject_reason": str,
}

PROMPT_TEMPLATE = """Validate this US property lead from Maricopa County public records.
Owner: {owner_name}
Address: {property_address}, {city}, {state} {zip}
APN: {apn}
Property type hint: {property_type}
Assessed value: {assessed_value}

Return JSON only. Mark government-only entities or clearly invalid records as is_valid_lead=false. LLC/trust owners are valid.

Respond with a JSON object containing exactly these fields:
- is_valid_lead (boolean true or false, not a string)
- property_type_normalized (string, e.g. SFR)
- clean_owner_name (string)
- reject_reason (string, use empty string "" if valid)
"""


# #region agent log
def _debug_log(message: str, data: dict, hypothesis_id: str, location: str, run_id: str = "groq-debug") -> None:
    payload = {
        "sessionId": "82dbfd",
        "timestamp": int(time.time() * 1000),
        "location": location,
        "message": message,
        "data": {**data, "runId": run_id},
        "hypothesisId": hypothesis_id,
        "runId": run_id,
    }
    line = json.dumps(payload, ensure_ascii=False) + "\n"
    for path in LOG_PATHS:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line)
            break
        except OSError:
            continue


# #endregion


def clean_zip(z: str) -> str:
    s = str(z or "").strip()
    m = re.search(r"\d{5}", s)
    return m.group(0) if m else s


def rule_clean(rows: list[dict]) -> list[dict]:
    out: list[dict] = []
    for row in rows:
        owner = str(row.get("owner_name") or "").strip()
        owner = re.sub(r"\s+", " ", owner)
        prop = str(row.get("property_address") or "").strip()
        apn = str(row.get("apn") or "").strip()
        state = str(row.get("state") or "AZ").strip().upper()[:2] or "AZ"
        reject = []
        if not owner:
            reject.append("missing_owner")
        if not apn:
            reject.append("missing_apn")
        if not prop:
            reject.append("missing_address")
        if reject:
            continue
        out.append(
            {
                **row,
                "owner_name": owner,
                "property_address": prop,
                "apn": apn,
                "state": state,
                "zip": clean_zip(row.get("zip", "")),
                "rule_reject": reject,
                "rule_valid": True,
            }
        )
    return out


def validate_schema(parsed: dict) -> tuple[bool, list[str]]:
    issues: list[str] = []
    if not isinstance(parsed, dict):
        return False, ["not_object"]
    for key, expected_type in EXPECTED_KEYS.items():
        if key not in parsed:
            issues.append(f"missing:{key}")
            continue
        val = parsed[key]
        if not isinstance(val, expected_type):
            issues.append(f"type:{key}={type(val).__name__},expected={expected_type.__name__}")
    return len(issues) == 0, issues


def extract_json(content: str) -> tuple[dict | None, str]:
    text = content.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text), ""
    except json.JSONDecodeError as exc:
        return None, f"json_decode:{exc}"


def call_groq(api_key: str, prompt: str, model: str) -> dict:
    body = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You extract structured data. Reply with valid JSON only, no markdown.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _load_env_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if key:
        return key
    for env_path in (ROOT / ".env", Path("/data/project/.env")):
        if not env_path.exists():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("GROQ_API_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


def main() -> int:
    api_key = _load_env_key()
    if not api_key:
        print("GROQ_API_KEY not set", file=sys.stderr)
        return 1

    model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    indices = [int(x) for x in os.environ.get("TEST_INDICES", "0,1,2").split(",") if x.strip()]

    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    leads = rule_clean(payload.get("records") or [])

    _debug_log(
        "groq_validate_start",
        {"model": model, "lead_count": len(leads), "indices": indices},
        "H0",
        "test_groq_validate.py:main",
    )

    for idx in indices:
        if idx >= len(leads):
            _debug_log(
                "groq_validate_skip",
                {"index": idx, "reason": "index_out_of_range"},
                "H0",
                "test_groq_validate.py:main",
            )
            continue

        lead = leads[idx]
        prompt = PROMPT_TEMPLATE.format(
            owner_name=lead.get("owner_name", ""),
            property_address=lead.get("property_address", ""),
            city=lead.get("city", ""),
            state=lead.get("state", ""),
            zip=lead.get("zip", ""),
            apn=lead.get("apn", ""),
            property_type=lead.get("property_type", ""),
            assessed_value=lead.get("assessed_value", ""),
        )

        _debug_log(
            "groq_validate_item_start",
            {
                "index": idx,
                "lead_id": lead.get("lead_id", ""),
                "owner_name_len": len(str(lead.get("owner_name", ""))),
                "apn": lead.get("apn", ""),
            },
            "H0",
            "test_groq_validate.py:main",
        )

        try:
            resp = call_groq(api_key, prompt, model)
            content = resp["choices"][0]["message"]["content"]
            parsed, decode_err = extract_json(content)
            ok, issues = validate_schema(parsed or {})

            _debug_log(
                "groq_validate_item_result",
                {
                    "index": idx,
                    "lead_id": lead.get("lead_id", ""),
                    "raw_content_preview": content[:500],
                    "parsed": parsed,
                    "schema_ok": ok,
                    "schema_issues": issues,
                    "decode_error": decode_err,
                    "usage": resp.get("usage", {}),
                },
                "H1" if not ok and parsed else ("H3" if decode_err else "H2"),
                "test_groq_validate.py:main",
            )
            print(json.dumps({"index": idx, "schema_ok": ok, "issues": issues, "parsed": parsed}, ensure_ascii=False))
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
            _debug_log(
                "groq_validate_http_error",
                {"index": idx, "status": exc.code, "body_preview": err_body},
                "H4",
                "test_groq_validate.py:main",
            )
            print(json.dumps({"index": idx, "error": err_body}), file=sys.stderr)
        except Exception as exc:
            _debug_log(
                "groq_validate_exception",
                {"index": idx, "error_type": type(exc).__name__, "error": str(exc)[:500]},
                "H4",
                "test_groq_validate.py:main",
            )
            print(json.dumps({"index": idx, "error": str(exc)}), file=sys.stderr)

        time.sleep(1.5)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
