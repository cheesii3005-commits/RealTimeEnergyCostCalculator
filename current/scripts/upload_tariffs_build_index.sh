#!/usr/bin/env bash
set -euo pipefail

# Robust upload + index builder using a Python indexer (avoids jq quoting issues).
# Usage: ./current/scripts/upload_tariffs_build_index.sh
# Ensure backend is running at API (default http://127.0.0.1:8000)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
API="http://127.0.0.1:8000"
TARIFF_DIR="$REPO_ROOT/current/tariffs"
OUT_JSON="$REPO_ROOT/frontend/public/tariffs_index.json"
TMP_OUTPUT="/tmp/tariff_upload_results.$$"

# --- FIX: Export these variables so the Python sub-processes can read them ---
export TARIFF_DIR
export OUT_JSON
export TMP_OUTPUT

echo "Script dir: $SCRIPT_DIR"
echo "Repo root: $REPO_ROOT"
echo "Tariff dir: $TARIFF_DIR"
echo "Output index: $OUT_JSON"
echo "Uploading tariffs to $API/upload-tariff"

mkdir -p "$(dirname "$OUT_JSON")"
: > "$TMP_OUTPUT"

# Upload each file, record one JSON object per-line in TMP_OUTPUT
for file in "$TARIFF_DIR"/*/*.json; do
  [ -f "$file" ] || continue
  provider=$(basename "$(dirname "$file")")
  filename=$(basename "$file")
  echo "Uploading $provider/$filename ..."
  
  # 1. Upload the tariff file
  tmp_resp=$(mktemp)
  curl -sS -w "%{http_code}" -o "$tmp_resp" \
       -X POST "$API/upload-tariff" \
       -H "Content-Type: application/json" \
       --data-binary @"$file" >"$tmp_resp.http"

  http_code=$(cat "$tmp_resp.http")
  body=$(cat "$tmp_resp")

  if [ "$http_code" != "200" ]; then
    echo "⚠️  Upload failed for $provider/$filename (HTTP $http_code)" >&2
    echo "$body" >&2
  fi

  # 2. Process the response using Python and pipe the resulting JSON line directly to TMP_OUTPUT
  # This uses a subshell to safely read the `$resp` variable (which may contain quotes) via stdin.
  (
    python3 - <<PY
import json, sys
provider = "$provider"
filename = "$filename"
with open("$tmp_resp", "r", encoding="utf-8") as fh:
    resp_str = fh.read().strip()

obj = {"provider": provider, "file": filename, "response": None}
try:
    obj_resp = json.loads(resp_str)
    obj["response"] = obj_resp
except Exception:
    obj["response"] = resp_str

print(json.dumps(obj))
PY
  ) >> "$TMP_OUTPUT"
  rm -f "$tmp_resp" "$tmp_resp.http"
done
echo "Uploads complete; building index via Python..."
# Build the index using Python:
python3 - <<'PY'
import json, os, sys

# Use the exported environment variables
TARIFF_DIR = os.environ.get('TARIFF_DIR')
TMP_OUTPUT = os.environ.get('TMP_OUTPUT')
OUT_JSON = os.environ.get('OUT_JSON')

# Safety check for paths (though exported variables should ensure they are set)
if not TARIFF_DIR or not TMP_OUTPUT or not OUT_JSON:
    print("FATAL ERROR: Environment variables TARIFF_DIR, TMP_OUTPUT, or OUT_JSON are missing.", file=sys.stderr)
    sys.exit(1)

# read upload results
mapping = {}  # (provider, file) -> response obj (which is a dict or string)
if os.path.exists(TMP_OUTPUT):
    with open(TMP_OUTPUT, 'r', encoding='utf-8') as fh:
        for line in fh:
            line=line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                # cannot parse upload result JSON line
                continue
            key = (obj.get('provider'), obj.get('file'))
            mapping[key] = obj.get('response') # This is the original API response (dict or string)

# Now scan tariff files
index = {}
if not os.path.isdir(TARIFF_DIR):
    print("Tariff dir not found:", TARIFF_DIR, file=sys.stderr)
    open(OUT_JSON,'w', encoding='utf-8').write(json.dumps({}, indent=2))
    sys.exit(0)

for provider_dir in sorted(os.listdir(TARIFF_DIR)):
    provider_path = os.path.join(TARIFF_DIR, provider_dir)
    if not os.path.isdir(provider_path):
        continue
    entries = []
    for fname in sorted(os.listdir(provider_path)):
        if not fname.lower().endswith('.json'):
            continue
        fpath = os.path.join(provider_path, fname)
        try:
            with open(fpath, 'r', encoding='utf-8') as tf:
                tariff_json = json.load(tf)
        except Exception:
            # can't parse tariff file — skip but include file name
            tariff_code = ""
            title = ""
        else:
            tariff_code = tariff_json.get('tariff_code','')
            title = tariff_json.get('meta',{}).get('source_document', tariff_json.get('provider',''))
        
        resp = mapping.get((provider_dir, fname))
        tv_id = None
        
        # Extract tariff_version_id from the response payload
        payload = None
        if isinstance(resp, dict):
            payload = resp.get("response", resp)
        elif isinstance(resp, str):
            # Sometimes response is a JSON string
            try:
                payload = json.loads(resp)
            except Exception:
                payload = None

        # If the payload itself contains a nested response dict
        if isinstance(payload, dict) and "response" in payload and isinstance(payload["response"], dict):
            payload = payload["response"]

        if isinstance(payload, dict):
            for k in ('tariff_version_id', 'tariff_version', 'id', 'tariffId', 'tariff_id', 'tariff_version.id'):
                if k in payload:
                    tv_id = payload[k]
                    break
        
        # Ensure tv_id is numeric if possible
        try:
            if tv_id is not None:
                tv_id = int(tv_id)
        except Exception:
            tv_id = None # leave as None if it can't be converted
            
        entry = {
            "file": fname,
            "tariff_code": tariff_code,
            "title": title,
            "tariff_version_id": tv_id
        }
        entries.append(entry)
    index[provider_dir] = entries

# write index to OUT_JSON dir (ensure dir exists)
outdir = os.path.dirname(OUT_JSON)
os.makedirs(outdir, exist_ok=True)
with open(OUT_JSON, 'w', encoding='utf-8') as outfh:
    json.dump(index, outfh, indent=2, ensure_ascii=False)

print("Wrote index to", OUT_JSON, file=sys.stderr)
PY
# End python block

# Move the generated file into repo if the python step used defaults (just ensure OUT_JSON exists)
if [ -f "$OUT_JSON" ]; then
  echo "Index written to $OUT_JSON"
else
  echo "ERROR: Index file not created. Check $TMP_OUTPUT for upload responses."
  echo "Debug file location: $TMP_OUTPUT"
fi

echo "Done. If any tariff uploads failed to return tariff_version_id, inspect the tmp file:"
echo "  cat $TMP_OUTPUT | sed -n '1,200p'"
echo "  Or: less $TMP_OUTPUT"