"""Fetch sample leads using stdlib only (no pip required)."""

import json
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://gis.mcassessor.maricopa.gov/arcgis/rest/services/Parcels/MapServer/0/query"
WHERE = "ZIP IN ('85004','85006','85008') AND LC_CUR LIKE '2%' AND OWNER_NAME IS NOT NULL"
OUT_FIELDS = "APN,OWNER_NAME,PHYS_ADDR,MAIL_ADDR1,CITY,ZIP,FCV_CUR,LC_CUR"


def normalize(attrs):
    now = datetime.now(timezone.utc).isoformat()
    apn = str(attrs.get("APN") or "").strip()
    return {
        "lead_id": f"maricopa_{apn.replace('-', '')}",
        "source": "maricopa_arcgis",
        "owner_name": str(attrs.get("OWNER_NAME") or "").strip(),
        "mailing_address": str(attrs.get("MAIL_ADDR1") or "").strip(),
        "property_address": str(attrs.get("PHYS_ADDR") or "").strip(),
        "city": str(attrs.get("CITY") or "Phoenix").strip().title(),
        "state": "AZ",
        "zip": str(attrs.get("ZIP") or "")[:5],
        "apn": apn,
        "property_type": "SFR",
        "assessed_value": float(attrs.get("FCV_CUR") or 0) or None,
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


def main():
    params = urllib.parse.urlencode(
        {
            "where": WHERE,
            "outFields": OUT_FIELDS,
            "returnGeometry": "false",
            "resultRecordCount": 200,
            "f": "json",
        }
    )
    url = f"{BASE}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "USA-Lead-Machine/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode())
    records = [
        normalize(f["attributes"])
        for f in data.get("features", [])
        if f.get("attributes", {}).get("APN")
    ]
    out = Path(__file__).resolve().parents[1] / "samples" / "maricopa_sample_leads.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"count": len(records), "records": records}, indent=2), encoding="utf-8")
    print(f"Wrote {len(records)} records to {out}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Fetch failed: {exc}", file=sys.stderr)
        sys.exit(1)
