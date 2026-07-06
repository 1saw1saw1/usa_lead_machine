#!/usr/bin/env python3
"""Test Google Apps Script endpoints (read/append) with deploy verification."""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOG_PATHS = (ROOT / "debug-82dbfd.log", Path("/data/project/debug-82dbfd.log"))

URL = os.environ.get("GOOGLE_APPS_SCRIPT_URL", "").strip()
EXPECTED_VERSION = "1.1"


# #region agent log
def _debug_log(message: str, data: dict, hypothesis_id: str) -> None:
    payload = {
        "sessionId": "82dbfd",
        "timestamp": int(time.time() * 1000),
        "location": "test_apps_script.py",
        "message": message,
        "data": data,
        "hypothesisId": hypothesis_id,
        "runId": data.get("runId", "apps-script-read"),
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


def _load_url_from_env_file() -> str:
    for env_path in (ROOT / ".env", Path("/data/project/.env")):
        if not env_path.exists():
            continue
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("GOOGLE_APPS_SCRIPT_URL="):
                return line.split("=", 1)[1].strip()
    return ""


def get_json(url: str, method: str = "GET", payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
    if body.strip().startswith("<"):
        return {"ok": False, "error": "HTML response (redeploy Apps Script?)", "preview": body[:120]}
    return json.loads(body)


def deployment_id(url: str) -> str:
    marker = "/macros/s/"
    if marker not in url:
        return "unknown"
    tail = url.split(marker, 1)[1]
    return tail.split("/", 1)[0][:12] + "..."


def main() -> int:
    global URL
    if not URL:
        URL = _load_url_from_env_file()
    if not URL:
        print("FAIL: GOOGLE_APPS_SCRIPT_URL not set")
        return 1

    print("Deployment:", deployment_id(URL))
    print()

    ping = get_json(URL)
    live_version = ping.get("version", "missing")
    print("GET ping:", ping)
    _debug_log(
        "apps_script_ping",
        {"version": live_version, "expected": EXPECTED_VERSION, "deployment": deployment_id(URL)},
        "H1",
    )

    if live_version != EXPECTED_VERSION:
        print()
        print("BLOCKED: live Web App is still version", live_version, "— expected", EXPECTED_VERSION)
        print("Your editor code may be updated, but the Web App URL still serves OLD code.")
        print()
        print("Fix (do ALL steps):")
        print("  1. Google Sheet → Extensions → Apps Script")
        print("  2. Replace ALL code with templates/google_apps_script.gs from this project")
        print("  3. Ctrl+S save")
        print("  4. Deploy → Manage deployments → pencil icon on Web app")
        print("  5. Version → New version → Deploy")
        print("  6. Re-run this test — GET must show version 1.1")
        print()
        print("If still 1.0: Deploy → New deployment → Web app → copy NEW URL → update .env")
        return 1

    read_get_url = URL + "?" + urllib.parse.urlencode(
        {"action": "read", "tab": "raw_ingest", "status": "raw"}
    )
    read_get = get_json(read_get_url)
    read_get_count = len(read_get.get("rows") or [])
    print()
    print("GET read status=raw:", "ok=", read_get.get("ok"), "rows=", read_get_count)

    read_post = get_json(URL, method="POST", payload={"action": "read", "tab": "raw_ingest", "status": "raw"})
    read_post_count = len(read_post.get("rows") or [])
    print("POST read status=raw:", "ok=", read_post.get("ok"), "rows=", read_post_count, "error=", read_post.get("error", ""))

    read_all = get_json(URL, method="POST", payload={"action": "read", "tab": "raw_ingest"})
    read_all_count = len(read_all.get("rows") or [])
    print("POST read no filter:", "ok=", read_all.get("ok"), "rows=", read_all_count)

    _debug_log(
        "apps_script_read_result",
        {
            "post_ok": read_post.get("ok"),
            "post_error": read_post.get("error", ""),
            "post_rows_raw": read_post_count,
            "post_rows_all": read_all_count,
            "get_rows_raw": read_get_count,
        },
        "H2" if read_post.get("ok") and read_post_count == 0 else "H3",
    )

    if not read_post.get("ok"):
        print("READ error:", read_post.get("error"))
        return 1

    if read_post_count == 0 and read_all_count > 0:
        print()
        print("WARN: sheet has rows but none with status=raw.")
        print("Re-run WF-01 or set status column to 'raw' in raw_ingest.")
        return 1

    if read_post_count == 0:
        print()
        print("WARN: raw_ingest is empty. Run WF-01 first.")
        return 1

    sample = read_post["rows"][0]
    print()
    print("OK sample owner:", str(sample.get("owner_name", ""))[:40], "apn:", sample.get("apn", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
