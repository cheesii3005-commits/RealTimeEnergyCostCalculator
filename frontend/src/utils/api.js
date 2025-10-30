// frontend/src/utils/api.js
// Robust API helper that works across Vite / CRA / static runtime.
//
// Priority for API base:
// 1. runtime global: window.__API_BASE or globalThis.__API_BASE
// 2. bundler-provided envs (Vite / CRA) if available at build time
// 3. fallback default: http://127.0.0.1:8000

let API_BASE = "http://127.0.0.1:8000";

// 1) runtime override (set this in index.html if you serve static bundle)
try {
  if (typeof globalThis !== "undefined" && globalThis.__API_BASE) {
    API_BASE = String(globalThis.__API_BASE);
  } else if (typeof window !== "undefined" && window.__API_BASE) {
    API_BASE = String(window.__API_BASE);
  }
} catch (e) {
  // ignore
}

// 2) bundler-provided envs (these are replaced at build time)
// Use try/catch so referencing import.meta or process at runtime doesn't crash
try {
  // Vite: import.meta.env.VITE_API_BASE
  if (typeof import.meta !== "undefined" && import.meta && import.meta.env && import.meta.env.VITE_API_BASE) {
    API_BASE = String(import.meta.env.VITE_API_BASE);
  }
} catch (e) {
  // ignore
}

try {
  // CRA or other bundlers that replace process.env
  if (typeof process !== "undefined" && process && process.env) {
    API_BASE = String(process.env.VITE_API_BASE || process.env.REACT_APP_API_BASE || API_BASE);
  }
} catch (e) {
  // ignore
}

// Final normalization: ensure no trailing slash (optional)
API_BASE = API_BASE.replace(/\/+$/, "");

/* ---------- helpers ---------- */

async function parseResponseSafely(response) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function isFormData(body) {
  if (typeof FormData === "undefined") return false;
  return body instanceof FormData;
}

/**
 * Generic fetch wrapper.
 * - If body is FormData, we don't set Content-Type (let browser set multipart boundary)
 * - If options.headers has "Content-Type": null we'll omit the header (back-compat)
 */
async function apiCall(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;

  const defaultHeaders = {
    "Content-Type": "application/json",
  };

  // detect formdata
  const bodyIsForm = isFormData(options.body);

  // merge headers
  const providedHeaders = options.headers || {};
  const headers = bodyIsForm
    ? { ...providedHeaders } // don't set Content-Type if sending FormData
    : { ...defaultHeaders, ...providedHeaders };

  // remove explicit null content-type used as a signal
  if (headers["Content-Type"] === null) {
    delete headers["Content-Type"];
  }

  const config = {
    ...options,
    headers,
  };

  try {
    const response = await fetch(url, config);
    const parsed = await parseResponseSafely(response);

    if (!response.ok) {
      // Choose best message from parsed body
      const message =
        typeof parsed === "object" && parsed !== null
          ? parsed.detail || parsed.message || JSON.stringify(parsed)
          : String(parsed || `HTTP ${response.status}`);

      const err = new Error(message);
      err.status = response.status;
      err.body = parsed;
      throw err;
    }

    return parsed;
  } catch (err) {
    // normalize thrown thing
    if (!(err instanceof Error)) {
      throw new Error(String(err));
    }
    throw err;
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

export async function calculateInvoice(customerId, tariffVersionId, startDate, endDate, force = false) {
  const payload = {
    customer_id: Number(customerId),
    tariff_version_id: Number(tariffVersionId),
    start: new Date(startDate).toISOString(),
    end: new Date(endDate).toISOString(),
    force: !!force,
  };
  return apiCall("/calculate", {
    method: "POST",
    body: JSON.stringify(payload),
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
// Call like: uploadMeterData(file, optionalCustomerId)
export async function uploadMeterData(file, customerId) {
  const fd = new FormData();
  fd.append("file", file);
  if (customerId) fd.append("customer_id", String(customerId));
  return apiCall("/upload-meter", {
    method: "POST",
    headers: { "Content-Type": null }, // special signal to omit header
    body: fd,
  });
}

const api = {
  API_BASE,
  validateTariff,
  saveTariff,
  calculateInvoice,
  getCustomerBills,
  uploadMeterData,
};

export default api;
