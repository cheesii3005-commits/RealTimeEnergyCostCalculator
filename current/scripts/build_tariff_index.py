import os, json, sys

REPO_ROOT = os.getcwd()
TARIFF_DIR = os.path.join(REPO_ROOT, "current", "tariffs")
OUT_JSON = os.path.join(REPO_ROOT, "frontend", "public", "tariffs_index.json")

index = {}
if not os.path.isdir(TARIFF_DIR):
    print("Tariff dir not found:", TARIFF_DIR, file=sys.stderr)
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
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
            tariff_code = ""
            title = ""
        else:
            tariff_code = tariff_json.get('tariff_code','')
            title = tariff_json.get('meta',{}).get('source_document', tariff_json.get('provider',''))

        entry = {
            "file": fname,
            "tariff_code": tariff_code,
            "title": title,
            "tariff_version_id": None
        }
        entries.append(entry)
    index[provider_dir] = entries

os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
with open(OUT_JSON, 'w', encoding='utf-8') as outfh:
    json.dump(index, outfh, indent=2, ensure_ascii=False)

print("Wrote index to", OUT_JSON)
