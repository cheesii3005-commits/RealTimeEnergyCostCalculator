#!/usr/bin/env bash
set -euo pipefail

BASE="http://127.0.0.1:8000"
cases=(
  '{"customer_id":1,"tariff_version_id":2,"start":"2023-01-08T00:00:00+11:00","end":"2023-01-09T00:00:00+11:00","force":true}'
  '{"customer_id":1,"tariff_version_id":2,"start":"2023-08-08T00:00:00+10:00","end":"2023-08-09T00:00:00+10:00","force":true}'
)

echo "Running smoke tests against $BASE/calculate"
i=0
for payload in "${cases[@]}"; do
  i=$((i+1))
  echo "=== case $i ==="
  out=$(curl -sS -X POST "$BASE/calculate" -H "Content-Type: application/json" -d "$payload")
  echo "$out" | jq .
  # quick assertions
  total_cost=$(echo "$out" | jq -r '.total_cost // 0')
  total_usage=$(echo "$out" | jq -r '.total_usage // 0')
  if awk "BEGIN{exit !($total_cost > 0)}"; then
    echo " => OK: total_cost=$total_cost"
  else
    echo " => FAIL: total_cost is zero or missing"
    exit 2
  fi
  if awk "BEGIN{exit !($total_usage >= 0)}"; then
    echo " => OK: total_usage=$total_usage"
  fi
done

echo "Smoke tests passed."
