# Deploying CareerOS AI

This guide covers **two deployment options**:

- **Option A — Vercel + Render Free** *(fastest, zero server setup, best for a public portfolio demo with dummy data)*
- **Option B — Oracle Cloud Always Free VPS** *(24/7 persistent VM with Caddy HTTPS + Basic Auth)*

---

## Option A: Vercel + Render Free + Neon PostgreSQL (~5 Minutes)

> [!TIP]
> With **single-user authentication** (`AUTH_ENABLED=true`) and **free Neon PostgreSQL** (`DATABASE_URL`), your job applications, history, analysis reports, interview sessions, conversations, workflows, tasks, and extracted resume/document text **stay protected and persist across Render restarts**.
> Raw uploaded PDF/DOCX bytes on disk still reset on Render Free, while ChromaDB vectors **auto-rebuild from PostgreSQL** on first RAG search.

### 1. Create a Free PostgreSQL Database (Neon)
1. Sign in at https://neon.tech and create a free project (pick a region close to your Render service).
2. Copy the **Connection String** (looks like `postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require`).

### 2. Generate Your Auth Hash & Secret Key Locally (Never Commit These)
In PowerShell:
```powershell
Set-Location d:\CareerOS\backend
.\.venv\Scripts\python.exe -m app.core.auth
```
It prompts silently for a password and prints two lines: `AUTH_PASSWORD_HASH=...` and `AUTH_SECRET_KEY=...`.

### 3. Configure the Backend on Render (uses [`render.yaml`](../render.yaml))
1. Open **Render -> `careeros-api` -> Environment** (or **New + -> Blueprint** if creating fresh).
2. Set these environment variables:
   - **`DATABASE_URL`:** your Neon PostgreSQL connection string (`postgres://` and `postgresql://` both work)
   - **`LLM_API_KEY`:** your Google AI Studio Gemini key
   - **`CORS_ORIGINS`:** `https://<your-vercel-app>.vercel.app` *(exact URL, no trailing slash)*
   - **`AUTH_ENABLED`:** `true`
   - **`AUTH_USERNAME`:** `admin` *(or your preferred username)*
   - **`AUTH_PASSWORD_HASH`:** paste the `$2b$...` hash from step 2
   - **`AUTH_SECRET_KEY`:** paste the secret key from step 2
3. Save Changes — Render runs `alembic upgrade head` against PostgreSQL automatically and health-checks `/api/v1/health`.

### 4. Deploy the Frontend on Vercel (uses [`frontend/vercel.json`](../frontend/vercel.json))
1. Sign in at https://vercel.com with your GitHub account.
2. Click **Add New -> Project** -> import **`CareerOS`**.
3. Set **Root Directory** to **`frontend`**.
4. Under **Environment Variables**, add:
   - **`API_BASE_URL`** = `https://<your-render-app>.onrender.com/api/v1`
5. Click **Deploy** and open your Vercel URL — you'll be redirected to `/login` to sign in!
---

## Option B: Oracle Cloud Always Free VPS

Step-by-step guide to deploy **CareerOS AI** (`frontend/` + `backend/`) on a single **Oracle Cloud Always Free Ampere A1** Ubuntu VM using:

- **DuckDNS** — free subdomain pointing to your VM's public IP
- **Caddy** — automatic free HTTPS (Let's Encrypt) + Basic Auth login gate + reverse proxy
- **systemd** — keeps FastAPI running 24/7 and restarts automatically on reboot/crash

> [!IMPORTANT]
> This MVP has **no built-in user login screen**. Do **not** skip the **Caddy Basic Auth** block below before uploading real resumes, job notes, or personal data.

> [!TIP]
> **Quick one-command setup:** After completing Steps 1–3 below (VM, VCN ports 80/443, and DuckDNS), SSH into the VM and run [setup-oracle.sh](../scripts/setup-oracle.sh) to automate Steps 4–9:
> ```bash
> bash setup-oracle.sh
> ```
> *(If your GitHub repo is private, clone with a GitHub PAT or deploy key first.)*

---

## 1. Provision the Oracle Cloud VM

1. Sign up for Oracle Cloud Free Tier and pick a **home region** close to you (Always Free instances only work in your home region).
2. Create a Compute Instance:
   - **Image:** Ubuntu 24.04 LTS (`aarch64` / Arm64)
   - **Shape:** `VM.Standard.A1.Flex` — **1 OCPU / 6 GB RAM** (recommended over 2/12 GB so memory stays comfortably utilized above Oracle's 20% 7-day idle-reclamation floor while keeping plenty of headroom for PyTorch + `all-MiniLM-L6-v2` + ChromaDB).
   - **SSH Key:** Download and save your private key safely.
   - **Boot Volume:** Default (50 GB is plenty; SQLite + uploads + ChromaDB stay well under a few GB).
3. Reserve/note the instance's **Public IPv4 address**.

> [!TIP]
> If you hit *"Out of host capacity"*, retry later or switch availability domains. Upgrading to Pay-As-You-Go while staying inside Always Free limits (`2 OCPU / 12 GB RAM` total) also avoids Always Free idle reclamation.

---

## 2. Open Both Firewalls (Ports 80 & 443)

Oracle blocks HTTP/HTTPS in **two** places by default. Never expose port `8000` publicly.

1. **Oracle VCN Security List:**
   - Networking → Virtual Cloud Networks → your VCN → Subnet → Default Security List → **Add Ingress Rules**:
     - Source CIDR `0.0.0.0/0`, Protocol `TCP`, Destination Port `80`
     - Source CIDR `0.0.0.0/0`, Protocol `TCP`, Destination Port `443`
2. **Ubuntu firewall (`iptables` on Oracle Ubuntu images):**
   SSH into the VM and allow `80` and `443`:
   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

---

## 3. Set Up a Free Domain (DuckDNS)

1. Go to https://www.duckdns.org and sign in.
2. Create a free subdomain (e.g., `my-careeros` → `my-careeros.duckdns.org`).
3. Paste your Oracle VM's **Public IPv4 address** and click **update ip**.

*(Replace `my-careeros.duckdns.org` in all commands below with your actual domain.)*

---

## 4. Install System Dependencies on the VM

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl sqlite3 build-essential software-properties-common

# Install Node.js 24 LTS
curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash -
sudo apt install -y nodejs

# Install Python 3.9 (matches pinned requirements.txt) or use python3.11+ if updating pins
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.9 python3.9-venv python3.9-dev

# Install Caddy (official apt repo)
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

*(If `deadsnakes` does not publish Python 3.9 binaries for Arm64 Ubuntu 24.04 in your region, use Ubuntu's built-in `python3.12` venv and install unpinned/updated wheels compatible with Python 3.12, then verify with `pytest -q`.)*

---

## 5. Clone Repo & Set Up Backend

```bash
sudo mkdir -p /opt/careeros
sudo chown "$USER":"$USER" /opt/careeros
git clone https://github.com/<your-user>/CareerOS.git /opt/careeros
cd /opt/careeros/backend

python3.9 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
# Pre-install CPU-only PyTorch so Arm64 Linux stays lean (avoids multi-GB CUDA wheels)
.venv/bin/python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
.venv/bin/python -m pip install -r requirements.txt
```

Create `/opt/careeros/backend/.env` (never commit this file):

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Set at least:

```env
ENVIRONMENT=production
CORS_ORIGINS=https://my-careeros.duckdns.org
DATABASE_URL=sqlite:///./data/app.db
UPLOAD_DIR=./data/uploads
CHROMA_DIR=./data/chroma
LLM_PROVIDER=gemini
LLM_API_KEY=<your-google-ai-studio-key>
LLM_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=all-MiniLM-L6-v2
AGENT_MAX_RETRIES=2
```

Run database migrations:

```bash
cd /opt/careeros/backend
.venv/bin/alembic upgrade head
```

---

## 6. Build the Angular Frontend

The production build automatically swaps `environment.ts` → `environment.prod.ts` (`apiBaseUrl: '/api/v1'`), so Caddy can serve both frontend and API on one domain with zero CORS issues:

```bash
cd /opt/careeros/frontend
npm ci
npx ng build
```

Built static files are output to `/opt/careeros/frontend/dist/frontend/browser`.

---

## 7. Run FastAPI as a `systemd` Service

Create `/etc/systemd/system/careeros-api.service`:

```ini
[Unit]
Description=CareerOS AI FastAPI Backend
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/careeros/backend
ExecStart=/opt/careeros/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

*(Change `User=ubuntu` if your VM username differs.)*

Enable and verify:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now careeros-api
sudo systemctl status careeros-api
curl -sf http://127.0.0.1:8000/api/v1/dashboard/stats
```

---

## 8. Configure Caddy (HTTPS + Basic Auth + SPA Routing)

Generate a password hash (keep the password safe; you will be prompted once per browser session):

```bash
caddy hash-password
```

Edit `/etc/caddy/Caddyfile`:

```caddyfile
my-careeros.duckdns.org {
    encode gzip zstd

    # Protect the entire app (API + UI) until built-in authentication is added.
    basic_auth {
        admin <PASTE_HASH_FROM_caddy_hash-password>
    }

    # Proxy API requests to FastAPI (same origin — no CORS errors)
    handle /api/* {
        reverse_proxy 127.0.0.1:8000
    }

    # Serve Angular static bundle with SPA fallback for deep links (/analyzer, /agent)
    handle {
        root * /opt/careeros/frontend/dist/frontend/browser
        try_files {path} /index.html
        file_server
    }
}
```

*(Note: Caddy v2.8+ uses `basic_auth`. On older Caddy releases, rename it to `basicauth`.)*

Validate and reload Caddy:

```bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

Open `https://my-careeros.duckdns.org` in your browser, sign in with your Basic Auth credentials, and verify Dashboard, Analyzer, and Agent.

---

## 9. Daily Backups (SQLite + Uploads + ChromaDB)

Create `/opt/careeros/backup.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

BACKUP_ROOT="/opt/careeros-backups"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
DEST="${BACKUP_ROOT}/${STAMP}"
mkdir -p "$DEST"

# Safe online SQLite backup (never just cp a live DB file)
sqlite3 /opt/careeros/backend/data/app.db ".backup '${DEST}/app.db'"
cp -a /opt/careeros/backend/data/uploads "${DEST}/uploads" 2>/dev/null || true
cp -a /opt/careeros/backend/data/chroma "${DEST}/chroma" 2>/dev/null || true

# Compress and retain the last 14 backups
tar -czf "${BACKUP_ROOT}/careeros-${STAMP}.tar.gz" -C "$BACKUP_ROOT" "$STAMP"
rm -rf "$DEST"
find "$BACKUP_ROOT" -name 'careeros-*.tar.gz' -mtime +14 -delete
```

Make it executable and schedule daily at 03:00 UTC:

```bash
chmod +x /opt/careeros/backup.sh
(crontab -l 2>/dev/null; echo "0 3 * * * /opt/careeros/backup.sh") | crontab -
```

---

## 10. Updating After a Git Push

```bash
cd /opt/careeros
git pull origin main

# Backend
cd /opt/careeros/backend
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/alembic upgrade head
sudo systemctl restart careeros-api

# Frontend
cd /opt/careeros/frontend
npm ci
npx ng build
```

*(No Caddy restart needed after rebuilding static files.)*

---

## Troubleshooting

- **`502 Bad Gateway`:** Check `sudo journalctl -u careeros-api -n 50 --no-pager`.
- **Site won't load / SSL cert fails:** Verify DuckDNS IP matches your Oracle Public IP **and** ports `80`/`443` are open in both VCN Security List and `iptables`.
- **First RAG upload takes ~20–30s:** Normal — `all-MiniLM-L6-v2` downloads once from Hugging Face and loads into RAM on first use.
- **Gemini `NotFound` or `503`:** Confirm `LLM_API_KEY` and `LLM_MODEL=gemini-3.5-flash-lite` in `/opt/careeros/backend/.env`, then `sudo systemctl restart careeros-api`.
