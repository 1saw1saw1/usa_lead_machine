"""Generate realistic Maricopa-style sample leads (offline fallback)."""

import json
import random
import sys
from datetime import datetime, timezone
from pathlib import Path

STREETS = [
    "N 7TH ST", "E MONROE ST", "W ADAMS ST", "N 16TH ST", "E VAN BUREN ST",
    "S CENTRAL AVE", "N 24TH ST", "E MCDOWELL RD", "W THOMAS RD", "N 32ND ST",
    "E ROOSEVELT ST", "S 1ST AVE", "N 19TH AVE", "E INDIAN SCHOOL RD", "W CAMELBACK RD",
]
FIRST = ["JAMES", "MARIA", "ROBERT", "PATRICIA", "MICHAEL", "LINDA", "DAVID", "BARBARA",
         "JUAN", "CARMEN", "AKRAM", "FARAH", "WILLIAM", "ELIZABETH", "RICHARD"]
LAST = ["SMITH", "JOHNSON", "GARCIA", "MARTINEZ", "WILLIAMS", "BROWN", "JONES", "MILLER",
        "DAVIS", "RODRIGUEZ", "WILSON", "ANDERSON", "THOMAS", "TAYLOR", "MOORE"]
LLC_SUFFIX = ["HOLDINGS LLC", "PROPERTIES LLC", "INVESTMENTS LLC", "TRUST", "ESTATE"]
ZIPS = ["85004", "85006", "85008", "85009", "85012"]


def apn(area: int, book: int, parcel: int) -> str:
    return f"{area:03d}-{book:02d}-{parcel:03d}"


def record(i: int) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    area = random.randint(100, 170)
    book = random.randint(10, 99)
    parcel = random.randint(100, 999)
    apn_val = apn(area, book, parcel)
    num = random.randint(100, 9999)
    street = random.choice(STREETS)
    city = random.choice(["PHOENIX", "PHOENIX", "TEMPE", "MESA"])
    zip_code = random.choice(ZIPS)

    if i % 7 == 0:
        owner = f"{random.choice(LLC_SUFFIX).replace(' LLC', '')} {random.choice(LLC_SUFFIX)}"
    elif i % 5 == 0:
        owner = f"{random.choice(LAST)}/{random.choice(LAST)} FAMILY TR"
    else:
        owner = f"{random.choice(FIRST)} {random.choice(LAST)}"

    addr = f"{num} {street}"
    value = round(random.uniform(85000, 420000), 2)

    return {
        "lead_id": f"maricopa_{apn_val.replace('-', '')}",
        "source": "maricopa_arcgis",
        "owner_name": owner,
        "mailing_address": f"{addr}, {city.title()}, AZ {zip_code}",
        "property_address": addr,
        "city": city.title(),
        "state": "AZ",
        "zip": zip_code,
        "apn": apn_val,
        "property_type": "SFR",
        "assessed_value": value,
        "distress_signal": random.choice(["", "", "", "tax_delinquent_candidate"]),
        "phone": "",
        "email": "",
        "lead_score": None,
        "status": "raw",
        "propstream_batch_id": "",
        "last_verified_at": now,
        "notes": "sample_data_offline — replace by running run_parser.py against live ArcGIS",
        "ingested_at": now,
    }


def main():
    random.seed(42)
    records = [record(i) for i in range(200)]
    out = Path(__file__).resolve().parents[2] / "samples" / "maricopa_sample_leads.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"count": len(records), "records": records, "meta": {"source": "offline_generator", "live_fetch": "python scripts/run_parser.py --limit 200"}}
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {len(records)} records to {out}")


if __name__ == "__main__":
    main()
