#!/usr/bin/env bash
# One-command setup script for deploying CareerOS AI on an Oracle Cloud Always Free Ubuntu 24.04 VM.
# Run as a normal sudo-capable user (e.g. ubuntu):
#   bash setup-oracle.sh
# Secrets are prompted silently and written only to local files on this VM.

set -euo pipefail

if [[ "${EUID}" -eq 0 ]]; then
  echo "ERROR: Run this script as your normal user (e.g. ubuntu), not root."
  exit 1
fi

APP_DIR="/opt/careeros"
RUN_USER="${USER}"

read -r -p "DuckDNS/custom domain (e.g. my-careeros.duckdns.org): " DOMAIN
DOMAIN="${DOMAIN#https://}"
DOMAIN="${DOMAIN#http://}"
DOMAIN="${DOMAIN%/}"
if [[ -z "${DOMAIN}" ]]; then
  echo "ERROR: Domain is required."
  exit 1
fi

read -r -p "Git repository URL (HTTPS) [https://github.com/arun4012/CareerOS.git]: " REPO_URL
REPO_URL="${REPO_URL:-https://github.com/arun4012/CareerOS.git}"

read -r -p "Basic Auth username [admin]: " AUTH_USER
AUTH_USER="${AUTH_USER:-admin}"

read -r -s -p "Basic Auth password (hidden): " AUTH_PASS
echo
if [[ -z "${AUTH_PASS}" ]]; then
  echo "ERROR: Basic Auth password cannot be empty."
  exit 1
fi

read -r -s -p "Gemini LLM_API_KEY (hidden, leave blank to configure later): " GEMINI_KEY
echo

echo "==> Opening Ubuntu firewall ports 80 and 443 (if iptables rules missing)"
for PORT in 80 443; do
  if ! sudo iptables -C INPUT -m state --state NEW -p tcp --dport "${PORT}" -j ACCEPT 2>/dev/null; then
    sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport "${PORT}" -j ACCEPT
  fi
done
if command -v netfilter-persistent >/dev/null 2>&1; then
  sudo netfilter-persistent save
fi

echo "==> Installing system dependencies"
sudo apt-get update -y
sudo apt-get install -y git curl sqlite3 build-essential software-properties-common \
  debian-keyring debian-archive-keyring apt-transport-https

if ! command -v node >/dev/null 2>&1 || [[ "$(node -v | cut -d. -f1 | tr -d v)" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash -
  sudo apt-get install -y nodejs
fi

if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | sudo tee /etc/apt/sources.list.d/caddy-stable.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y caddy
fi

PYTHON_BIN=""
if command -v python3.9 >/dev/null 2>&1; then
  PYTHON_BIN="python3.9"
else
  sudo add-apt-repository -y ppa:deadsnakes/ppa || true
  sudo apt-get update -y || true
  if sudo apt-get install -y python3.9 python3.9-venv python3.9-dev; then
    PYTHON_BIN="python3.9"
  else
    PYTHON_BIN="$(command -v python3)"
    echo "WARN: Python 3.9 unavailable for this architecture; falling back to ${PYTHON_BIN}."
  fi
fi

echo "==> Cloning/updating repository in ${APP_DIR}"
sudo mkdir -p "${APP_DIR}"
sudo chown "${RUN_USER}:${RUN_USER}" "${APP_DIR}"
if [[ -d "${APP_DIR}/.git" ]]; then
  git -C "${APP_DIR}" pull --ff-only origin main
else
  git clone "${REPO_URL}" "${APP_DIR}"
fi

echo "==> Setting up backend virtual environment"
cd "${APP_DIR}/backend"
if [[ ! -d .venv ]]; then
  "${PYTHON_BIN}" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 || true
.venv/bin/python -m pip install -r requirements.txt

ENV_FILE="${APP_DIR}/backend/.env"
if [[ ! -f "${ENV_FILE}" ]]; then
  cat > "${ENV_FILE}" <<EOF
APP_DISPLAY_NAME=CareerOS AI
API_PREFIX=/api/v1
ENVIRONMENT=production
CORS_ORIGINS=https://${DOMAIN}
DATABASE_URL=sqlite:///./data/app.db
UPLOAD_DIR=./data/uploads
MAX_UPLOAD_SIZE_MB=5
CHROMA_DIR=./data/chroma
LLM_PROVIDER=gemini
LLM_API_KEY=${GEMINI_KEY}
LLM_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=all-MiniLM-L6-v2
AGENT_MAX_RETRIES=2
EOF
  chmod 600 "${ENV_FILE}"
else
  echo "INFO: Keeping existing ${ENV_FILE} unchanged."
fi

echo "==> Running database migrations"
.venv/bin/alembic upgrade head

echo "==> Building Angular production bundle"
cd "${APP_DIR}/frontend"
npm ci
npx ng build

echo "==> Installing systemd service (careeros-api)"
sudo tee /etc/systemd/system/careeros-api.service >/dev/null <<EOF
[Unit]
Description=CareerOS AI FastAPI Backend
After=network.target

[Service]
Type=simple
User=${RUN_USER}
WorkingDirectory=${APP_DIR}/backend
ExecStart=${APP_DIR}/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now careeros-api

echo "==> Configuring Caddy with automatic HTTPS and Basic Auth"
PASS_HASH="$(printf '%s\n' "${AUTH_PASS}" | caddy hash-password)"
unset AUTH_PASS GEMINI_KEY

sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
${DOMAIN} {
    encode gzip zstd

    basic_auth {
        ${AUTH_USER} ${PASS_HASH}
    }

    handle /api/* {
        reverse_proxy 127.0.0.1:8000
    }

    handle {
        root * ${APP_DIR}/frontend/dist/frontend/browser
        try_files {path} /index.html
        file_server
    }
}
EOF
unset PASS_HASH

sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy

echo "==> Setting up daily backup script (03:00 UTC)"
cat > "${APP_DIR}/backup.sh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="/opt/careeros-backups"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
DEST="${BACKUP_ROOT}/${STAMP}"
mkdir -p "$DEST"

sqlite3 /opt/careeros/backend/data/app.db ".backup '${DEST}/app.db'"
cp -a /opt/careeros/backend/data/uploads "${DEST}/uploads" 2>/dev/null || true
cp -a /opt/careeros/backend/data/chroma "${DEST}/chroma" 2>/dev/null || true

tar -czf "${BACKUP_ROOT}/careeros-${STAMP}.tar.gz" -C "$BACKUP_ROOT" "$STAMP"
rm -rf "$DEST"
find "$BACKUP_ROOT" -name 'careeros-*.tar.gz' -mtime +14 -delete
EOF
chmod +x "${APP_DIR}/backup.sh"
(crontab -l 2>/dev/null | grep -v '/opt/careeros/backup.sh' || true; echo "0 3 * * * /opt/careeros/backup.sh") | crontab -

echo "==> Verifying local backend health"
sleep 2
curl -sf http://127.0.0.1:8000/api/v1/dashboard/stats >/dev/null && echo "API_LOCAL_HEALTH=OK"

echo
echo "Setup complete! Open https://${DOMAIN} in your browser."
echo "Remember: ports 80 and 443 must also be open in Oracle's VCN Security List."
