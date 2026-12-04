#!/usr/bin/env bash
set -euo pipefail

# Copies synthetic mock PDFs, sources_mock.yaml, and db_records_mock.json into data/.
# Use scripts/reset_empty_data.sh afterwards to restore clean empty placeholders.

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MOCK_ROOT="${REPO_ROOT}/tests/fixtures/mock_demo"

python3 "${REPO_ROOT}/scripts/generate_mock_data.py" 2>/dev/null || \
  "${REPO_ROOT}/backend/.venv/bin/python" "${REPO_ROOT}/scripts/generate_mock_data.py"

cp "${MOCK_ROOT}/sources_mock.yaml" "${REPO_ROOT}/data/sources.yaml"
cp "${MOCK_ROOT}/db_records_mock.json" "${REPO_ROOT}/data/db_records_mock.json"
for svc in trade_licence birth_certificate death_certificate property_tax; do
  mkdir -p "${REPO_ROOT}/data/pdfs/${svc}"
  cp "${MOCK_ROOT}/pdfs/${svc}/mock_${svc}.pdf" "${REPO_ROOT}/data/pdfs/${svc}/"
done

echo "Mock PDFs, sources.yaml, and db_records_mock.json copied into data/."
