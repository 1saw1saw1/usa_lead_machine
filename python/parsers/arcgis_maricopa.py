"""Maricopa County Assessor — ArcGIS Parcels REST client."""

from __future__ import annotations

import json
import socket
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

BASE_URL = (
    "https://gis.mcassessor.maricopa.gov/arcgis/rest/services/Parcels/MapServer/0"
)
DEFAULT_OUT_FIELDS = (
    "APN,OWNER_NAME,PHYS_ADDR,MAIL_ADDR1,MAIL_CITY,MAIL_STATE,MAIL_ZIP,"
    "CITY,ZIP,FCV_CUR,LC_CUR,SUBNAME"
)
RESIDENTIAL_CLASS_PREFIX = "2"
REQUEST_TIMEOUT = 60
PAGE_SIZE = 1000
REQUEST_DELAY_SEC = 0.3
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
        "runId": data.get("runId", "pre-fix"),
    }
    for path in (DEBUG_LOG, Path(__file__).resolve().parents[1] / "debug-82dbfd.log"):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + "\n")
            break
        except OSError:
            continue


def _probe_connectivity(host: str, port: int = 443, timeout: float = 8.0) -> dict:
    result = {"host": host, "port": port, "ok": False, "error": ""}
    try:
        ip = socket.gethostbyname(host)
        result["ip"] = ip
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        result["ok"] = True
    except OSError as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def diagnose_connectivity(run_id: str = "pre-fix") -> dict:
    probes = {
        "arcgis_gis": _probe_connectivity("gis.mcassessor.maricopa.gov"),
        "assessor_main": _probe_connectivity("mcassessor.maricopa.gov"),
        "google_control": _probe_connectivity("www.google.com"),
    }
    _debug_log(
        "connectivity_probe",
        {"runId": run_id, "probes": probes},
        "H1",
        "arcgis_maricopa.py:diagnose_connectivity",
    )
    return probes


# #endregion


def _legal_class_to_type(code: str | None) -> str:
    if not code:
        return "Unknown"
    code = str(code).strip()
    if code.startswith("1"):
        return "Commercial"
    if code.startswith("2"):
        return "SFR"
    if code.startswith("3"):
        return "Vacant"
    if code.startswith("4"):
        return "Land"
    return "Unknown"


def _parse_value(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", "").strip())
    except ValueError:
        return None


def _build_mailing(attrs: dict[str, Any]) -> str:
    parts = [
        str(attrs.get("MAIL_ADDR1") or "").strip(),
        str(attrs.get("MAIL_CITY") or "").strip(),
        str(attrs.get("MAIL_STATE") or "AZ").strip(),
        str(attrs.get("MAIL_ZIP") or "").strip(),
    ]
    line = ", ".join(p for p in parts[:1] if p)
    city_state_zip = " ".join(p for p in parts[1:] if p)
    if line and city_state_zip:
        return f"{line}, {city_state_zip}"
    return line or city_state_zip


def _normalize_record(attrs: dict[str, Any], source: str = "maricopa_arcgis") -> dict[str, Any]:
    apn = str(attrs.get("APN") or "").strip()
    owner = str(attrs.get("OWNER_NAME") or "").strip()
    property_address = str(attrs.get("PHYS_ADDR") or attrs.get("PROP_ADDR") or "").strip()
    city = str(attrs.get("CITY") or "PHOENIX").strip().upper()
    zip_code = str(attrs.get("ZIP") or "").strip()
    if len(zip_code) > 5:
        zip_code = zip_code[:5]

    now = datetime.now(timezone.utc).isoformat()
    lead_id = f"maricopa_{apn.replace('-', '')}" if apn else f"maricopa_{uuid.uuid4().hex[:12]}"

    return {
        "lead_id": lead_id,
        "source": source,
        "owner_name": owner,
        "mailing_address": _build_mailing(attrs),
        "property_address": property_address,
        "city": city.title() if city else "Phoenix",
        "state": "AZ",
        "zip": zip_code,
        "apn": apn,
        "property_type": _legal_class_to_type(attrs.get("LC_CUR")),
        "assessed_value": _parse_value(attrs.get("FCV_CUR")),
        "distress_signal": "",
        "phone": "",
        "email": "",
        "lead_score": None,
        "status": "raw",
        "propstream_batch_id": "",
        "last_verified_at": now,
        "notes": "",
        "ingested_at": now,
    }


def _build_where_clause(zip_codes: list[str], residential_only: bool = True) -> str:
    clauses: list[str] = []
    if zip_codes:
        zips = ", ".join(f"'{z.strip()}'" for z in zip_codes if z.strip())
        clauses.append(f"ZIP IN ({zips})")
    if residential_only:
        clauses.append(f"LC_CUR LIKE '{RESIDENTIAL_CLASS_PREFIX}%'")
    clauses.append("OWNER_NAME IS NOT NULL")
    clauses.append("OWNER_NAME <> ''")
    return " AND ".join(clauses)


def fetch_parcels(
    zip_codes: list[str] | None = None,
    limit: int = 200,
    residential_only: bool = True,
    where_override: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch parcel records from Maricopa ArcGIS REST API with pagination."""
    zip_codes = zip_codes or ["85004", "85006", "85008"]
    where = where_override or _build_where_clause(zip_codes, residential_only)
    collected: list[dict[str, Any]] = []
    offset = 0

    session = requests.Session()
    session.headers.update({"User-Agent": "USA-Lead-Machine/1.0 (public-records-research)"})

    # #region agent log
    diagnose_connectivity()
    _debug_log(
        "fetch_parcels_start",
        {"zip_codes": zip_codes, "limit": limit, "where": where, "base_url": BASE_URL},
        "H2",
        "arcgis_maricopa.py:fetch_parcels",
    )
    # #endregion

    while len(collected) < limit:
        batch_size = min(PAGE_SIZE, limit - len(collected))
        params = {
            "where": where,
            "outFields": DEFAULT_OUT_FIELDS,
            "returnGeometry": "false",
            "resultOffset": offset,
            "resultRecordCount": batch_size,
            "f": "json",
        }
        try:
            response = session.get(f"{BASE_URL}/query", params=params, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
        except requests.RequestException as exc:
            # #region agent log
            _debug_log(
                "fetch_parcels_request_failed",
                {
                    "offset": offset,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                    "url_host": "gis.mcassessor.maricopa.gov",
                },
                "H3",
                "arcgis_maricopa.py:fetch_parcels",
            )
            # #endregion
            raise
        payload = response.json()

        if payload.get("error"):
            raise RuntimeError(f"ArcGIS error: {payload['error']}")

        features = payload.get("features") or []
        if not features:
            break

        for feature in features:
            attrs = feature.get("attributes") or {}
            record = _normalize_record(attrs)
            if record["owner_name"] and record["apn"]:
                collected.append(record)
            if len(collected) >= limit:
                break

        if not payload.get("exceededTransferLimit", False) and len(features) < batch_size:
            break

        offset += len(features)
        time.sleep(REQUEST_DELAY_SEC)

    return collected[:limit]


def fetch_by_apn(apn: str) -> dict[str, Any] | None:
    """Fetch a single parcel by APN."""
    safe_apn = apn.replace("'", "''")
    where = f"APN = '{safe_apn}'"
    records = fetch_parcels(limit=1, where_override=where, zip_codes=[])
    return records[0] if records else None
