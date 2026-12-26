#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${SDR_REPO_DIR:-$HOME/projects/sdr-playbook-lms}"
API_URL="${SDR_API_URL:-http://127.0.0.1:8000}"

check_go_live() {
  echo "== 1. Repo & Git =="
  git -C "$REPO_DIR" status -s
  git -C "$REPO_DIR" rev-parse --abbrev-ref HEAD

  echo "== 2. Tests =="
  if [ -x "$REPO_DIR/.venv/bin/pytest" ]; then
    (cd "$REPO_DIR" && .venv/bin/pytest -q)
  else
    echo "WARN: .venv/bin/pytest not found"
  fi

  echo "== 3. Live API & Ledger =="
  curl -sf --max-time 5 "$API_URL/health" && echo ""
  curl -sf --max-time 5 "$API_URL/ledger/verify" && echo ""

  echo "== 4. Persistence Check =="
  local ledger="$REPO_DIR/exports/audit_ledger.jsonl"
  if [ -f "$ledger" ]; then
    wc -l "$ledger"
  else
    echo "WARN: $ledger missing"
  fi
  if [ ! -f "$REPO_DIR/exports/idempotency_keys.jsonl" ]; then
    echo "BLOCKER: exports/idempotency_keys.jsonl missing (idempotency replay not yet persisted)"
  fi

  echo "== 5. Quick Auth / Env Hygiene =="
  grep -rnE "API_KEY|AUTH|SECRET|CORS" "$REPO_DIR/backend" || echo "WARN: No auth/secret wiring found in backend/"
}

print_env_template() {
  cat <<'ENVEOF'
export SDR_PLAYBOOK_DATA_DIR=/var/lib/sdr-playbook-lms/exports
export SDR_ACTIVE_SYLLABUS_VERSION=2026.12.4
export SDR_API_KEY=<rotate-strong-random-key>
export SDR_ALLOWED_ORIGINS=https://console.example.com
export UVICORN_HOST=127.0.0.1
export UVICORN_PORT=8000
ENVEOF
}

print_systemd_unit() {
  cat <<UNITEOF
[Unit]
Description=SDR Playbook LMS API (single-process, single-writer)
After=network.target

[Service]
Type=simple
User=sdrlms
WorkingDirectory=$REPO_DIR
EnvironmentFile=/etc/sdr-playbook-lms/api.env
ExecStart=$REPO_DIR/.venv/bin/uvicorn backend.api.main:app --host 127.0.0.1 --port 8000 --proxy-headers
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNITEOF
}

print_caddy_conf() {
  cat <<'CADDYEOF'
lms.example.com {
  encode gzip
  @disallowed path /docs /redoc /openapi.json
  respond @disallowed 404

  request_body {
    max_size 1MB
  }

  reverse_proxy 127.0.0.1:8000
}
CADDYEOF
}

case "${1:-check}" in
  check)        check_go_live ;;
  env-template) print_env_template ;;
  systemd-unit) print_systemd_unit ;;
  caddy-conf)   print_caddy_conf ;;
  *)
    echo "Usage: $0 {check|env-template|systemd-unit|caddy-conf}" >&2
    exit 2
    ;;
esac
