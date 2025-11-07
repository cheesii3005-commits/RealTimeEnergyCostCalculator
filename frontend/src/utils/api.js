// frontend/src/utils/api.js
// Robust API helper that works across Vite / CRA / static runtime.
//
// Priority for API base:
// 1. runtime global: globalThis.__API_BASE or window.__API_BASE
// 2. bundler-provided envs (Vite / CRA) if available at build time
// 3. fallback default: http://127.0.0.1:8000

let API_BASE = 'http://127.0.0.1:8000';

// 1) runtime override (set this in index.html if you serve static bundle)
try {
  if (typeof globalThis !== 'undefined' && globalThis.__API_BASE) {
    API_BASE = String(globalThis.__API_BASE);
  } else if (typeof window !== 'undefined' && window.__API_BASE) {
    API_BASE = String(window.__API_BASE);
  }
} catch (e) {
  // ignore
}

// 2) bundler-provided envs (these are replaced at build time)
// Use try/catch so referencing import.meta or process at runtime doesn't crash
try {
  // Vite: import.meta.env.VITE_API_BASE (works only in module context)
  if (typeof import.meta !== 'undefined' && import.meta.env && import.meta.env.VITE_API_BASE) {
    API_BASE = String(import.meta.env.VITE_API_BASE);
  }
} catch (e) {
  // ignore
}

try {
  // CRA or other bundlers that replace process.env
  if (typeof process !== 'undefined' && process && process.env) {
    API_BASE = String(process.env.VITE_API_BASE || process.env.REACT_APP_API_BASE || API_BASE);
  }
} catch (e) {
  // ignore
}

// Final normalization: ensure no trailing slash
API_BASE = String(API_BASE).replace(/\/+$/, "");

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
    if (!res.ok) {
      let bodyText = '';
      try { bodyText = await res.text(); } catch (e) { bodyText = ''; }
      throw new Error(`API ${res.status} ${res.statusText}${bodyText ? ' - ' + bodyText.substring(0,300) : ''}`);
    }
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) return await res.json();
    return await res.text();
  } catch (err) {
    const e = new Error(`Failed to fetch ${url}: ${err && err.message ? err.message : String(err)}`);
    e.original = err;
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

export async function calculateInvoice(customerId, tariffVersionId = 0, startDate, endDate, debug=false) {
  // Build request body to match backend CalcStoreRequest Pydantic model
  const payload = {
    customer_id: Number(customerId || 0),
    tariff_version_id: Number(tariffVersionId || 0),
    // pydantic/fastapi will parse ISO date/time strings to datetime
    start: startDate || "",
    end: endDate || "",
    force: !!debug
  };

  // Use apiCall helper which sets JSON Content-Type by default
  return apiCall('/calculate', {
    method: 'POST',
    body: JSON.stringify(payload)
  });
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
