// frontend/src/utils/api.js
// Robust API helper that works across Vite / CRA / static runtime.
//
// Priority for API base:
// 1. runtime global: globalThis.__API_BASE or window.__API_BASE
// 2. bundler-provided envs (Vite / CRA) if available at build time
// 3. fallback default: http://127.0.0.1:8000

// change to let to allow reassignment
let API_BASE = 'http://127.0.0.1:8000';

// runtime override (optional)
try {
  if (typeof globalThis !== 'undefined' && globalThis.__API_BASE) {
    API_BASE = String(globalThis.__API_BASE);
  } else if (typeof window !== 'undefined' && window.__API_BASE) {
    API_BASE = String(window.__API_BASE);
  }
} catch (e) { /* ignore */ }

// build-time env for Vite
try {
  if (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE) {
    API_BASE = String(import.meta.env.VITE_API_BASE);
  }
} catch (e) {}

try {
  if (typeof process !== 'undefined' && process && process.env) {
    API_BASE = String(process.env.VITE_API_BASE || process.env.REACT_APP_API_BASE || API_BASE);
  }
} catch (e) {}

API_BASE = String(API_BASE).replace(/\/+$/, "");
// temporary debug — remove once stable
console.log('utils/api.js: API_BASE =', API_BASE);


/* ---------- helpers ---------- */
function buildUrl(path) {
  if (!path) return API_BASE;
  if (/^https?:\/\//i.test(path)) return path;
  return API_BASE.replace(/\/$/, '') + (path.startsWith('/') ? path : '/' + path);
}

async function apiCall(path, options = {}) {
  const url = buildUrl(path);
  try {
    const defaultHeaders = { 'Content-Type': 'application/json' };
    // If the caller passed FormData as body, don't force Content-Type
    if (options && options.body && typeof FormData !== 'undefined' && options.body instanceof FormData) {
      delete defaultHeaders['Content-Type'];
    }
    const res = await fetch(url, {
      credentials: 'include',
      headers: { ...(options.headers || {}), ...defaultHeaders },
      ...options,
    });

    // Read body text early so we can attach it to thrown errors
    const bodyText = await (async () => {
      try { return await res.text(); } catch (e) { return ''; }
    })();

    if (!res.ok) {
      // Try to parse structured JSON if present
      let parsed = null;
      try { parsed = bodyText ? JSON.parse(bodyText) : null; } catch (e) { parsed = null; }

      const err = new Error(`API ${res.status} ${res.statusText}${bodyText ? ' - ' + bodyText.substring(0, 300) : ''}`);
      // Attach useful extras so callers can inspect
      err.status = res.status;
      err.statusText = res.statusText;
      err.bodyText = bodyText;
      if (parsed) err.body = parsed;
      throw err;
    }

    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) {
      // parse JSON
      try { return JSON.parse(await res.text()); } catch (e) { return {}; }
    }
    return bodyText;
  } catch (err) {
    const e = new Error(`Failed to fetch ${url}: ${err && err.message ? err.message : String(err)}`);
    e.original = err;
    // preserve structured details if they exist
    if (err && (err.body || err.bodyText)) {
      e.body = err.body || null;
      e.bodyText = err.bodyText || null;
      e.status = err.status || null;
    }
    throw e;
  }
}

/* ---------- exported endpoints (match your backend) ---------- */

export async function validateTariff(tariffData) {
  return apiCall("/validate", {
    method: "POST",
    body: JSON.stringify(tariffData),
  });
}

export async function saveTariff(tariffData) {
  return apiCall("/upload-tariff", {
    method: "POST",
    body: JSON.stringify(tariffData),
  });
}

export async function listTariffs() {
  return apiCall('/tariffs', { method: 'GET' });
}

export async function listTariffPlans(tariffVersionId) {
  const url = `${API_BASE}/tariffs/${tariffVersionId}/plans`;
  const res = await fetch(url);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`listTariffPlans failed: ${res.status} ${txt}`);
  }
  return res.json();
}

export async function calculateInvoice(cid, tvId, startIso, endIso, force = false, planName = null) {
  const url = `${API_BASE}/calculate`;
  // some backends expect 19-char ISO without trailing Z; keep the previous format you've used:
  const start = (startIso || '').slice(0, 19);
  const end = (endIso || '').slice(0, 19);

  const body = {
    customer_id: Number(cid),
    tariff_version_id: Number(tvId),
    start,
    end,
    force: Boolean(force),
  };

  if (planName) body.plan_name = planName;

  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(`calculateInvoice failed: ${res.status} ${txt}`);
  }
  return res.json();
}

export async function getCustomerBills(customerId, startDate, endDate, tariffVersionId) {
  const params = new URLSearchParams();
  if (startDate) params.append("start", new Date(startDate).toISOString());
  if (endDate) params.append("end", new Date(endDate).toISOString());
  if (tariffVersionId !== undefined && tariffVersionId !== null) params.append("tariff_version_id", String(tariffVersionId));
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return apiCall(`/customers/${customerId}/bills${suffix}`, {
    method: "GET",
  });
}

// Optional: upload meter data (multipart)
// Call like: uploadMeterData(formData)
export async function uploadMeterData(formData) {
  const url = buildUrl('/upload-meter');
  try {
    const res = await fetch(url, {
      method: 'POST',
      body: formData,
      credentials: 'include'
    });
    if (!res.ok) {
      let t = '';
      try { t = await res.text(); } catch {}
      throw new Error(`Upload failed ${res.status} ${res.statusText}${t ? ' - ' + t : ''}`);
    }
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) return await res.json();
    return await res.text();
  } catch (err) {
    const e = new Error(`Failed to upload to ${url}: ${err && err.message ? err.message : String(err)}`);
    e.original = err;
    throw e;
  }
}

const api = {
  API_BASE,
  buildUrl,
  apiCall,
  validateTariff,
  saveTariff,
  listTariffs,
  calculateInvoice,
  getCustomerBills,
  uploadMeterData,
};

export default api;
