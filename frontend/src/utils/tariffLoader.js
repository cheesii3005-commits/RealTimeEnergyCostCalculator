const DEFAULT_API_BASE = (typeof window !== 'undefined' && window.__API_BASE) ? String(window.__API_BASE) : 'http://127.0.0.1:8000';

export async function loadTariffsIndex() {
  // 1) Try the backend API first (live DB)
  try {
    const apiBase = DEFAULT_API_BASE.replace(/\/$/, '');
    const apiUrl = `${apiBase}/tariffs`;
    const r2 = await fetch(apiUrl, { cache: "no-cache" });
    if (r2.ok) {
      const j = await r2.json();
      // normalize to the UI shape: return top-level array when possible
      const data = Array.isArray(j) ? j : (Array.isArray(j?.tariffs) ? j.tariffs : j);
      return { source: 'api', data: data || [] };
    } else {
      console.warn("Backend /tariffs returned non-OK status:", r2.status, r2.statusText);
    }
  } catch (e) {
    // If API fetch fails, we fall back to index below
    console.warn("Failed to fetch /tariffs from API, falling back to tariffs_index.json:", e);
  }

  // 2) Fallback to static index file (if present)
  try {
    const r = await fetch('/tariffs_index.json', { cache: "no-cache" });
    if (r.ok) {
      const data = await r.json();
      return { source: 'index', data: data || [] };
    }
  } catch (e) {
    console.warn("tariffs_index.json not available or failed to parse:", e);
  }

  // 3) Nothing available
  return { source: 'none', data: [] };
}