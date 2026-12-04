#!/usr/bin/env bash
set -euo pipefail

# Restores data/sources.yaml to empty placeholders and removes any mock files.
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cat > "${REPO_ROOT}/data/sources.yaml" <<'EOF'
# Official MCC sources configuration (user-provided).
# Leave empty until official MCC documents, URLs, and department names are supplied.
services:
  trade_licence:
    label: Trade licence
    department: ""
    pdfs: []
    web: []
  birth_certificate:
    label: Birth certificate
    department: ""
    pdfs: []
    web: []
  death_certificate:
    label: Death certificate
    department: ""
    pdfs: []
    web: []
  property_tax:
    label: Property tax
    department: ""
    pdfs: []
    web: []
allowed_domains: []
EOF

find "${REPO_ROOT}/data/pdfs" -name "mock_*.pdf" -delete
rm -f "${REPO_ROOT}/data/db_records_mock.json"
echo "Restored data/sources.yaml to empty placeholders and removed mock files."
echo "To also wipe DB & Chroma demo data in Docker, run: docker compose down -v && docker compose up -d --wait"
