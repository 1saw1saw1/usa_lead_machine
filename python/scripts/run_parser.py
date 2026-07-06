#!/usr/bin/env python3
"""CLI entry point for n8n Execute Command and local runs."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from parsers.arcgis_maricopa import diagnose_connectivity, fetch_parcels
from parsers.assessor_enrich import enrich_lead

SAMPLE_PATHS = (
    Path("/data/project/samples/maricopa_sample_leads.json"),
    Path("/data/samples/maricopa_sample_leads.json"),
    Path(__file__).resolve().parents[2] / "samples" / "maricopa_sample_leads.json",
)
DEBUG_LOG = Path("/data/project/debug-82dbfd.log")


# #region agent log
def _debug_log(message: str, data: dict, hypothesis_id: str, location: str) -> None:
    payload = {
        "sessionId": "82dbfd",
        "timestamp": int(time.time() * 1000),
        "location": location,
        "message": message,
        "data": data,
        "hypothesisId": hypothesis_id,
        "runId": data.get("runId", "post-fix"),
    }
    for path in (DEBUG_LOG, Path(__file__).resolve().parents[1] / "debug-82dbfd.log"):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            break
        except OSError:
            continue


# #endregion


def _load_sample(limit: int, zip_codes: list[str]) -> tuple[list[dict], Path]:
    for path in SAMPLE_PATHS:
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        records = payload.get("records") or []
        if zip_codes:
            zset = set(zip_codes)
            filtered = [r for r in records if str(r.get("zip", ""))[:5] in zset]
            if filtered:
                records = filtered
        return records[:limit], path
    raise FileNotFoundError("Sample file not found in /data/project/samples or /data/samples")


def main() -> int:
    parser = argparse.ArgumentParser(description="USA Lead Machine — public records parser")
    parser.add_argument("--county", default="maricopa", choices=["maricopa"])
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--zip", dest="zip_codes", default="85004,85006,85008")
    parser.add_argument("--enrich", action="store_true", help="Enrich via assessor search API")
    parser.add_argument("--output", choices=["json", "ndjson"], default="json")
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Do not use local sample JSON when ArcGIS is unreachable",
    )
    args = parser.parse_args()

    if args.county != "maricopa":
        print(json.dumps({"error": f"Unsupported county: {args.county}"}), file=sys.stderr)
        return 1

    zip_codes = [z.strip() for z in args.zip_codes.split(",") if z.strip()]
    fallback_used = False
    fallback_reason = ""
    sample_path = None

    try:
        records = fetch_parcels(zip_codes=zip_codes, limit=args.limit)
    except Exception as exc:
        fallback_reason = str(exc)
        _debug_log(
            "live_fetch_failed",
            {"error": fallback_reason[:500], "zip_codes": zip_codes, "limit": args.limit},
            "H4",
            "run_parser.py:main",
        )
        if args.no_fallback:
            print(json.dumps({"error": fallback_reason, "records": []}), file=sys.stderr)
            return 1
        try:
            records, sample_path = _load_sample(args.limit, zip_codes)
            fallback_used = True
            for record in records:
                record["notes"] = (
                    (record.get("notes") or "")
                    + " | fallback_sample: ArcGIS unreachable from this network; use US VPN for live data"
                ).strip(" |")
            _debug_log(
                "fallback_sample_loaded",
                {
                    "count": len(records),
                    "sample_path": str(sample_path),
                    "runId": "post-fix",
                },
                "H4",
                "run_parser.py:main",
            )
        except Exception as sample_exc:
            print(
                json.dumps(
                    {
                        "error": fallback_reason,
                        "fallback_error": str(sample_exc),
                        "records": [],
                    }
                ),
                file=sys.stderr,
            )
            return 1

    if args.enrich and not fallback_used:
        records = [enrich_lead(r) for r in records]

    meta = {
        "count": len(records),
        "records": records,
        "fallback": fallback_used,
        "fallback_reason": fallback_reason if fallback_used else "",
        "sample_path": str(sample_path) if sample_path else "",
        "connectivity": diagnose_connectivity(run_id="post-fix"),
    }

    if args.output == "ndjson":
        for record in records:
            print(json.dumps(record, ensure_ascii=False))
    else:
        print(json.dumps(meta, ensure_ascii=False, indent=2))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
