/**
 * USA Lead Machine — Google Sheets CRM backend
 *
 * Deploy: Extensions → Apps Script → paste this file → Deploy → Web app
 * Execute as: Me | Who has access: Anyone
 * Copy Web App URL to .env GOOGLE_APPS_SCRIPT_URL
 *
 * Spreadsheet must have tabs: raw_ingest, clean_leads, rejected_leads, master_leads, qc_dashboard
 */

const TABS = {
  raw_ingest: 'raw_ingest',
  clean_leads: 'clean_leads',
  rejected_leads: 'rejected_leads',
  master_leads: 'master_leads',
  qc_dashboard: 'qc_dashboard',
};

const HEADERS = [
  'lead_id', 'source', 'owner_name', 'mailing_address', 'property_address',
  'city', 'state', 'zip', 'apn', 'property_type', 'assessed_value',
  'distress_signal', 'phone', 'email', 'lead_score', 'status',
  'propstream_batch_id', 'last_verified_at', 'notes', 'ingested_at',
  'clean_owner_name', 'property_type_normalized', 'is_valid_lead', 'reject_reason',
];

function doPost(e) {
  try {
    const body = JSON.parse(e.postData.contents);
    const action = body.action || 'append';
    const tab = body.tab || TABS.raw_ingest;
    const rows = body.rows || (body.row ? [body.row] : []);

    const ss = SpreadsheetApp.getActiveSpreadsheet();

    if (action === 'read') {
      const sheet = ss.getSheetByName(tab);
      if (!sheet) {
        return jsonResponse({ ok: false, error: 'Tab not found: ' + tab });
      }
      const status = body.status || null;
      const data = readRows_(sheet, status);
      return jsonResponse({ ok: true, action: 'read', tab, rows: data, version: '1.1' });
    }

    if (action === 'qc_append') {
      const qcSheet = ss.getSheetByName(TABS.qc_dashboard);
      if (!qcSheet) {
        return jsonResponse({ ok: false, error: 'Tab not found: ' + TABS.qc_dashboard });
      }
      ensureQcHeaders_(qcSheet);
      qcSheet.appendRow([body.date, body.metric, body.value, body.action_needed]);
      return jsonResponse({ ok: true, action: 'qc_append' });
    }

    if (!rows.length) {
      return jsonResponse({ ok: false, error: 'No rows provided' });
    }

    const sheet = ss.getSheetByName(tab);
    if (!sheet) {
      return jsonResponse({ ok: false, error: 'Tab not found: ' + tab });
    }

    ensureHeaders_(sheet);

    if (action === 'append') {
      const appended = appendRows_(sheet, rows);
      return jsonResponse({ ok: true, action: 'append', tab, count: appended });
    }

    if (action === 'upsert') {
      const result = upsertByApn_(sheet, rows);
      return jsonResponse({ ok: true, action: 'upsert', tab, ...result });
    }

    return jsonResponse({ ok: false, error: 'Unknown action: ' + action });
  } catch (err) {
    return jsonResponse({ ok: false, error: String(err) });
  }
}

function doGet(e) {
  const params = (e && e.parameter) ? e.parameter : {};
  if (params.action === 'read') {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const tab = params.tab || TABS.raw_ingest;
    const sheet = ss.getSheetByName(tab);
    if (!sheet) {
      return jsonResponse({ ok: false, error: 'Tab not found: ' + tab, version: '1.1' });
    }
    const status = params.status || null;
    const data = readRows_(sheet, status);
    return jsonResponse({ ok: true, action: 'read', tab: tab, rows: data, version: '1.1' });
  }
  return jsonResponse({
    ok: true,
    service: 'usa-lead-machine-sheets',
    version: '1.1',
    features: ['read', 'append', 'upsert', 'qc_append'],
  });
}

function ensureHeaders_(sheet) {
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(HEADERS);
  }
}

function ensureQcHeaders_(sheet) {
  if (sheet.getLastRow() === 0) {
    sheet.appendRow(['date', 'metric', 'value', 'action_needed']);
  }
}

function rowToArray_(row) {
  return HEADERS.map(function (h) {
    const v = row[h];
    if (v === null || v === undefined) return '';
    if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
    return String(v);
  });
}

function appendRows_(sheet, rows) {
  const values = rows.map(rowToArray_);
  if (!values.length) return 0;
  const startRow = sheet.getLastRow() + 1;
  sheet.getRange(startRow, 1, startRow + values.length - 1, HEADERS.length).setValues(values);
  return values.length;
}

function upsertByApn_(sheet, rows) {
  const data = sheet.getDataRange().getValues();
  const headers = data[0] || HEADERS;
  const apnIdx = headers.indexOf('apn');
  const map = {};
  for (let i = 1; i < data.length; i++) {
    const apn = String(data[i][apnIdx] || '');
    if (apn) map[apn] = i + 1;
  }

  let created = 0;
  let updated = 0;
  let duplicates = 0;

  rows.forEach(function (row) {
    const apn = String(row.apn || '');
    if (!apn) return;
    const arr = rowToArray_(row);
    if (map[apn]) {
      sheet.getRange(map[apn], 1, 1, HEADERS.length).setValues([arr]); // numRows=1
      updated++;
    } else {
      sheet.appendRow(arr);
      map[apn] = sheet.getLastRow();
      created++;
    }
  });

  return { created, updated, duplicates };
}

function readRows_(sheet, statusFilter) {
  const data = sheet.getDataRange().getValues();
  if (data.length < 2) return [];
  const headers = data[0];
  const statusIdx = headers.indexOf('status');
  const rows = [];
  for (let i = 1; i < data.length; i++) {
    if (statusFilter && String(data[i][statusIdx]) !== statusFilter) continue;
    const obj = {};
    headers.forEach(function (h, j) {
      obj[h] = data[i][j];
    });
    rows.push(obj);
  }
  return rows;
}

function jsonResponse(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(
    ContentService.MimeType.JSON
  );
}
