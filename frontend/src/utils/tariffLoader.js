export async function loadTariffsIndex() {
  try {
    const r = await fetch('/tariffs_index.json', {cache: "no-cache"});
    if (r.ok) {
      const data = await r.json();
      return {source: 'index', data};
    }
  } catch (e) {
    // ignore and try API
    console.warn("tariffs_index.json not available, falling back to API", e);
  }

  try {
    const r2 = await fetch('http://127.0.0.1:8000/tariffs');
    if (r2.ok) {
      const j = await r2.json();
      // transform j.tariffs into the same structure expected by the UI
      return {source: 'api', data: j.tariffs || []};
    } else {
      console.error("Backend /tariffs returned", r2.status);
    }
  } catch (e) {
    console.error("Failed to fetch /tariffs", e);
  }
  return {source: 'none', data: []};
}
