# USA Lead Machine

**Automated US real estate lead pipeline** for wholesalers: Maricopa County public records → rule-based + AI cleaning → Google Sheets CRM → PropStream CSV export (optional skip trace).

![Stack](https://img.shields.io/badge/Stack-n8n%20%2B%20Python%20%2B%20Groq%20%2B%20Sheets-orange)
![n8n](https://img.shields.io/badge/n8n-2.x%20self--hosted-blue)
![Port](https://img.shields.io/badge/port-5682-blue)
![Budget](https://img.shields.io/badge/MVP%20core-%240-green)

---

## What it does

| Stage | Workflow | Output | Cost |
|-------|----------|--------|------|
| 1. Ingest | WF-01 | `raw_ingest` tab | $0 |
| 2. Clean & dedup | WF-02 | `clean_leads` + `rejected_leads` | $0 (Groq free tier) |
| 3. Export | WF-03 | `templates/PropStream_Export_*.csv` | $0 |
| 4. Skip trace | PropStream UI (manual) | phone/email | ~$99/mo |
| 5. Import | WF-04 | `master_leads` tab | $0 |
| 6. QC | WF-05 | `qc_dashboard` + Telegram | $0 |

**$0 MVP ceiling:** stages 1–3 run end-to-end without PropStream. You get owner, address, APN, and mailing info in Google Sheets — enough for mailers, list analysis, or manual outreach by address.

```mermaid
flowchart LR
  ArcGIS[Maricopa ArcGIS] --> Parser[Python parser]
  Parser --> Raw[raw_ingest]
  Raw --> Rules[Tier 1 rules]
  Rules -->|pass| Groq[Groq validate]
  Rules -->|reject| Rej1[rejected_leads]
  Groq --> Clean[clean_leads]
  Clean --> CSV[PropStream CSV]
  CSV --> PS[PropStream manual]
  PS --> Master[master_leads]
  Master --> QC[QC + Telegram]
```

---

## Features

- **Maricopa County, AZ** — ArcGIS REST parcel ingest (Phoenix ZIPs 85004, 85006, 85008)
- **Offline fallback** — 200-record sample JSON when ArcGIS is unreachable
- **Tier 1 rule engine** — gov/bank/utility owners, ZIP whitelist, SFR-only, assessed value range, generic entity names
- **Groq AI validation** — optional second pass (batch size 1 + 3s wait for free-tier TPM)
- **Google Sheets CRM** — Apps Script web app v1.1 (`read`, `append`, `upsert`, `qc_append`)
- **PropStream handoff** — CSV export/import (no PropStream API)
- **Telegram alerts** — export ready + daily QC (WF-03, WF-05)

---

## Quick start

### 1. Clone and configure

```powershell
git clone https://github.com/YOUR_USER/usa_lead_machine.git
cd usa_lead_machine
copy .env.example .env
```

Edit `.env`:

| Variable | Purpose |
|----------|---------|
| `GROQ_API_KEY` | [Groq console](https://console.groq.com/keys) |
| `GOOGLE_SHEETS_ID` | Spreadsheet ID from URL |
| `GOOGLE_APPS_SCRIPT_URL` | Web app URL after deploy |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Optional alerts |
| `PARSER_ZIP_CODES` | Default `85004,85006,85008` |

### 2. Google Sheets CRM

1. Create spreadsheet with tabs: `raw_ingest`, `clean_leads`, `rejected_leads`, `master_leads`, `qc_dashboard`
2. **Extensions → Apps Script** → paste [`templates/google_apps_script.gs`](templates/google_apps_script.gs)
3. **Deploy → Web app** (Execute as: Me, Access: Anyone)
4. Verify ping returns `"version": "1.1"` in browser
5. Put Web App URL in `.env` as `GOOGLE_APPS_SCRIPT_URL`

Test from Docker:

```powershell
docker compose up -d --build
docker exec usa_lead_n8n python3 /data/python/scripts/test_apps_script.py
```

Expected: `READ ok: True rows: N`

Column reference: [`templates/google_sheets_columns.md`](templates/google_sheets_columns.md)

### 3. n8n

Open **http://localhost:5682** → import all JSON from [`workflows/`](workflows/).

| Workflow | File |
|----------|------|
| 01 Ingest | `01_ingest_maricopa.json` |
| 02 Clean | `02_ai_clean_dedup.json` |
| 03 Export | `03_export_propstream_csv.json` |
| 04 Import | `04_import_propstream_results.json` |
| 05 QC | `05_qc_freshness_monitor.json` |

### 4. First run

| Step | Action |
|------|--------|
| 1 | WF-01 Manual → fills `raw_ingest` |
| 2 | WF-02 Manual → `clean_leads` + `rejected_leads` |
| 3 | WF-03 Manual → CSV in `templates/` + Telegram |

---

## WF-02: Tier 1 rejection rules

Rule rejects go to **Append rule rejected** → `rejected_leads` (no Groq call).

| Category | `reject_reason` examples |
|----------|--------------------------|
| Missing data | `missing_owner`, `missing_apn`, `missing_address` |
| Geography | `wrong_state`, `invalid_zip`, `zip_out_of_market` |
| Property | `property_type_not_sfr`, `missing_property_type` |
| Value | `assessed_value_too_low` (< $25k), `assessed_value_too_high` (> $750k) |
| Institutional owner | `owner_government`, `owner_institutional`, `owner_utility` |
| Placeholder | `invalid_owner_name` |
| Generic entity | `owner_generic_entity`, `owner_suspicious_name`, `owner_trust_generic`, `owner_llc_corporate` |

**Keeps:** individuals (`JOHN SMITH`), family trusts (`SMITH/JONES FAMILY TR`).

Groq pass → **Append ai rejected** only when `is_valid_lead: false` (rare with current prompt).

**Split In Batches wiring:**

```
loop  → Groq → Wait 3s → Split
done  → Dedup → Route → clean_leads / ai rejected
```

---

## PropStream (optional, ~$99/mo)

PropStream has **no API**. n8n handles CSV before and after; skip trace is manual.

1. Run WF-03 → open `templates/PropStream_Export_ps_YYYYMMDD.csv`
2. PropStream → Import List → Filter → Skip Trace
3. Export → save as `templates/PropStream_Import.csv`
4. Run WF-04 → check `master_leads` (`status: ready`)

See [PropStream runbook](#propstream-runbook) below.

---

## PropStream runbook

### A. Export n8n → PropStream

1. WF-03 Export PropStream CSV
2. Import CSV in PropStream (map Owner Name, Property Address, City, State, Zip, APN)

### B. Filter (strategy examples)

Vacant, absentee owner, high equity, SFR, years of ownership.

### C. Skip trace

Select records → Skip Trace → wait for phone/email.

### D. Import PropStream → n8n

1. Export CSV with Phone, Email columns
2. Save as `templates/PropStream_Import.csv`
3. Run WF-04

### E. Compliance

- Ingest uses US **public records** only
- Preserve DNC flags from PropStream in `notes`
- No auto-dial without TCPA review

---

## Python CLI

Inside Docker or locally:

```powershell
python python/scripts/run_parser.py --county maricopa --limit 200 --zip "85004,85006,85008"
docker exec usa_lead_n8n python3 /data/python/scripts/test_apps_script.py
```

Sample data: [`samples/maricopa_sample_leads.json`](samples/maricopa_sample_leads.json) (200 records).

---

## Project structure

```
usa_lead_machine/
├── docker-compose.yml      # n8n :5682, file access, env allowlist
├── Dockerfile.n8n          # n8n + Python 3.12
├── .env.example
├── workflows/              # 5 n8n workflow JSON files
├── python/
│   ├── parsers/            # arcgis_maricopa.py, assessor_enrich.py
│   └── scripts/            # run_parser.py, test_apps_script.py
├── schemas/lead_schema.json
├── templates/              # Apps Script, CSV templates
└── samples/                # offline Maricopa sample JSON
```

---

## Troubleshooting

| Issue | Fix |
|-------|-----|
| `No rows provided` on read | Redeploy Apps Script v1.1; use **New version** on existing deployment |
| GET ping shows `"version": "1.0"` | Old deployment — redeploy from `templates/google_apps_script.gs` |
| `$env` empty in n8n | Save `.env` to disk; `docker compose up -d --force-recreate` |
| CSV `not writable` | Set `N8N_RESTRICT_FILE_ACCESS_TO=/data/templates;/data/project` in compose |
| `fetch is not defined` in Code node | n8n 2.x sandbox — remove debug `fetch()` from Groq node |
| Groq 429 TPM | Split batch size = 1, Wait 3s, model `llama-3.1-8b-instant` |
| All leads → clean, 0 rejected | Tier 1 may not cover your case — extend rules in Rule Based Clean |
| ArcGIS timeout | Uses sample fallback; try US VPN for live data |
| WF-04 file not found | Place `templates/PropStream_Import.csv` |

---

## Budget

| Component | Cost |
|-----------|------|
| n8n self-hosted | $0 |
| Groq API | $0 (free tier) |
| Maricopa public data | $0 |
| Google Sheets + Apps Script | $0 |
| Telegram | $0 |
| **PropStream skip trace** | **~$99/mo when ready** |

---

## Roadmap

- [ ] Tier 2 Groq — stricter AI reject prompt
- [ ] Second county (Cook IL / Socrata)
- [ ] APN re-verification schedule
- [ ] CRM migration to GoHighLevel at scale

---

## License

MIT — use at your own risk. You are responsible for TCPA, DNC, and data compliance in your market.
