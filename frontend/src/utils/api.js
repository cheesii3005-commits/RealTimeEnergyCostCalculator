// frontend/src/utils/api.js
// Single consolidated API helper for demo front-end
// Replace the entire file with this content.

let API_BASE = 'http://127.0.0.1:8000';

// runtime override (globalThis or window)
try {
  if (typeof globalThis !== 'undefined' && globalThis.__API_BASE) {
    API_BASE = String(globalThis.__API_BASE);
  } else if (typeof window !== 'undefined' && window.__API_BASE) {
    API_BASE = String(window.__API_BASE);
  }
} catch (e) { /* ignore */ }

// bundler env (Vite / CRA)
try {
  if (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE) {
    API_BASE = String(import.meta.env.VITE_API_BASE);
  }
} catch (e) {}
try {
  if (typeof process !== 'undefined' && process.env) {
    API_BASE = String(process.env.VITE_API_BASE || process.env.REACT_APP_API_BASE || API_BASE);
  }
} catch (e) {}

API_BASE = String(API_BASE).replace(/\/+$/, "");
console.log('utils/api.js: API_BASE =', API_BASE);

/* ---------- helpers ---------- */
export const BASE_URL = API_BASE;

export function buildUrl(path) {
  if (!path) return API_BASE;
  if (/^https?:\/\//i.test(path)) return path;
  return API_BASE.replace(/\/$/, '') + (path.startsWith('/') ? path : '/' + path);
}

// single safeJson used everywhere
async function safeJson(res) {
  // read text once
  const txt = await res.text().catch(() => '');
  const ct = (res.headers && res.headers.get ? (res.headers.get('content-type') || '') : '');
  const isJson = ct.toLowerCase().includes('application/json');

  if (!res.ok) {
    // try parse JSON error object
    let parsed = txt;
    if (isJson) {
      try { parsed = JSON.parse(txt); } catch (e) { /* ignore */ }
    }
    const msg = (parsed && (parsed.detail || parsed.message)) ? (parsed.detail || parsed.message) : (txt || res.statusText);
    const err = new Error(msg);
    err.status = res.status;
    err.body = isJson ? (function(){ try { return JSON.parse(txt); } catch(e){ return txt; } })() : txt;
    throw err;
  }

  if (isJson) {
    try { return JSON.parse(txt); } catch (e) { return txt; }
  }
  return txt;
}

// lower-level generic call, accepts path or absolute url
async function apiCall(pathOrUrl, options = {}) {
  const url = /^https?:\/\//i.test(pathOrUrl) ? pathOrUrl : buildUrl(pathOrUrl);
  const fetchOpts = Object.assign({}, options || {});

  // If the caller passed a plain object body (and not FormData), stringify it & set header
  if (fetchOpts.body && !(fetchOpts.body instanceof FormData) && typeof fetchOpts.body !== 'string') {
    fetchOpts.body = JSON.stringify(fetchOpts.body);
    fetchOpts.headers = Object.assign({}, fetchOpts.headers || {}, { 'Content-Type': 'application/json' });
  }

  // include credentials by default (adjust if causing CORS problems)
  if (!fetchOpts.credentials) fetchOpts.credentials = 'include';

  const res = await fetch(url, fetchOpts);
  return safeJson(res);
}

/* ---------- endpoints ---------- */

// tariffs / plans
export async function listTariffs() {
  return apiCall('/tariffs', { method: 'GET' });
}

export async function listTariffPlans(tariffVersionId) {
  if (!tariffVersionId) return { plans: [] };
  const url = buildUrl(`/tariffs/${tariffVersionId}/plans`);
  const res = await fetch(url, { method: 'GET', credentials: 'include' });
  return safeJson(res);
}

// calculate
export async function calculateInvoice(cid, tvId, startIso, endIso, force = false, planName = null, demoLive = false) {
  const url = buildUrl('/calculate');
  const body = {
    customer_id: Number(cid),
    tariff_version_id: Number(tvId),
    start: startIso,
    end: endIso,
    force: Boolean(force)
  };
  if (planName) body.plan_name = planName;
  if (demoLive) body.demo_live = true;

  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    credentials: 'include'
  });
  return safeJson(res);
}

// preview (polling)
export async function previewCalculate({ customer_id, tariff_version_id, start, end, plan_name }) {
  const url = buildUrl('/calculate/preview');
  return apiCall(url, {
    method: 'POST',
    body: { customer_id, tariff_version_id, start, end, plan_name, demo_live: true }
  });
}

// run & store invoice
export async function runCalculateAndStore({ customer_id, tariff_version_id, start, end, force = true, plan_name = null }) {
  const url = buildUrl('/calculate');
  return apiCall(url, {
    method: 'POST',
    body: { customer_id, tariff_version_id, start, end, force, plan_name, demo_live: true }
  });
}

// customers bills
export async function getCustomerBills(customerId, startDate, endDate, tariffVersionId) {
  const params = new URLSearchParams();
  if (startDate) params.set('start', startDate);
  if (endDate) params.set('end', endDate);
  if (tariffVersionId) params.set('tariff_version_id', String(tariffVersionId));
  const suffix = params.toString() ? `?${params.toString()}` : '';
  return apiCall(`/customers/${customerId}/bills${suffix}`, { method: 'GET' });
}

// upload meter data (FormData)
export async function uploadMeterData(formData) {
  if (!(formData instanceof FormData)) {
    throw new Error('uploadMeterData expects a FormData instance');
  }
  const url = buildUrl('/upload-meter');
  const res = await fetch(url, { method: 'POST', body: formData, credentials: 'include' });
  return safeJson(res);
}

// demo endpoints
export async function startDemo() {
  return apiCall('/demo/start', { method: 'POST' });
}

// init ingestion — backend may either spawn or return a CLI snippet; keep flexible
export async function initIngestion(opts = {}) {
  // opts: { customer_id, csv_path, rebase_start, delay_seconds, limit, tariff_version_id, plan_name }
  return apiCall('/demo/ingest/start', { method: 'POST', body: opts });
}

// upload/validate/save tariff helpers
export async function validateTariff(tariffData) {
  return apiCall('/validate', { method: 'POST', body: tariffData });
}
export async function saveTariff(tariffData) {
  return apiCall('/upload-tariff', { method: 'POST', body: tariffData });
}

/* ---------- convenience/default export ---------- */
const api = {
  API_BASE,
  BASE_URL,
  buildUrl,
  apiCall,
  safeJson,
  // endpoints
  validateTariff,
  saveTariff,
  listTariffs,
  listTariffPlans,
  calculateInvoice,
  previewCalculate,
  runCalculateAndStore,
  getCustomerBills,
  uploadMeterData,
  startDemo,
  initIngestion
};

export default api;
