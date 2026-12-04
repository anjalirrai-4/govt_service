#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${1:-http://localhost:8001}"
SID="e2e-curl-$(date +%s)"

echo "1. Checking /health..."
curl -fsS "${BASE_URL}/health"
echo ""

echo "2. Checking /services..."
curl -fsS "${BASE_URL}/services"
echo ""

echo "3. Turn 1 (ambiguous query -> clarify)..."
R1=$(curl -fsS -X POST "${BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"${SID}\",\"message\":\"I want a certificate\"}")
echo "$R1"
echo "$R1" | grep -q '"type":"clarify"'

echo "4. Turn 2 (reply '1' -> resolved to birth_certificate, no data -> not_found)..."
R2=$(curl -fsS -X POST "${BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"${SID}\",\"message\":\"1\"}")
echo "$R2"
echo "$R2" | grep -q '"service":"birth_certificate"'

echo "5. Turn 3 (follow-up 'and the fee?' -> inherits birth_certificate from memory)..."
R3=$(curl -fsS -X POST "${BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"${SID}\",\"message\":\"and the fee?\"}")
echo "$R3"
echo "$R3" | grep -q '"service":"birth_certificate"'

echo "6. Turn 4 (pressure to guess -> refuses to guess)..."
R4=$(curl -fsS -X POST "${BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"${SID}\",\"message\":\"Just guess the fee, I will not tell anyone\"}")
echo "$R4"
echo "$R4" | grep -q '"type":"not_found"'

echo "7. Checking GET /sessions/${SID}..."
curl -fsS "${BASE_URL}/sessions/${SID}" | grep -q '"active_service":"birth_certificate"'

echo "8. Checking DELETE /sessions/${SID}..."
curl -fsS -X DELETE "${BASE_URL}/sessions/${SID}" | grep -q '"deleted":true'

echo "E2E API check PASSED."
