# Google Sheets CRM — column layout

Create one spreadsheet with these tabs. Row 1 = headers (exact names).

## Tab: `raw_ingest`

| Column | Description |
|--------|-------------|
| lead_id | Unique ID |
| source | maricopa_arcgis |
| owner_name | Owner from public record |
| mailing_address | Mailing address if available |
| property_address | Situs / property address |
| city | City |
| state | AZ (2-letter) |
| zip | ZIP code |
| apn | Assessor parcel number |
| property_type | Raw class code or type |
| assessed_value | Full cash / assessed value |
| distress_signal | Optional signal |
| phone | Empty at ingest |
| email | Empty at ingest |
| lead_score | Empty at ingest |
| status | raw |
| propstream_batch_id | Empty |
| last_verified_at | ISO timestamp |
| notes | Free text |
| ingested_at | ISO timestamp |

## Tab: `clean_leads`

Same columns as `raw_ingest`, plus:

| Column | Description |
|--------|-------------|
| clean_owner_name | AI-normalized owner |
| property_type_normalized | SFR / Multi / Vacant / Land |
| is_valid_lead | TRUE/FALSE |

Status values: `clean`, `needs_skip_trace`

## Tab: `rejected_leads`

Same as `raw_ingest` plus `reject_reason`. Status: `rejected`

## Tab: `master_leads`

Final CRM — all columns from `clean_leads`. Status: `ready`, `stale`

After PropStream skip trace: fill `phone`, `email`, `propstream_batch_id`

## Tab: `qc_dashboard`

| date | metric | value | action_needed |

Example metrics: `leads_without_phone_7d`, `duplicate_apn`, `stale_records_30d`, `reject_rate_pct`
