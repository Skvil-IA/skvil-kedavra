# Skvil Infrastructure Guide

Replicable setup for deploying Skvil on a fresh Ubuntu 22.04/24.04 VPS with Cloudflare Proxy.

## Architecture

```
User → Cloudflare Proxy (SSL termination + WAF + DDoS) → VPS Nginx (Origin Certificate) → Docker (skvil-kedavra-api :8000)
```

- **Cloudflare**: DNS proxy (orange cloud), SSL mode: Full (Strict), Origin Certificate
- **Nginx**: reverse proxy, rate limiting, security headers, static landing page
- **Docker**: skvil-kedavra-api container bound to 127.0.0.1:8000, 512MB memory limit
- **SQLite**: WAL mode, stored in `/opt/skvil-kedavra/data/skvil-kedavra.db`
- **CI/CD**: GitHub Actions → build Docker image → push to GHCR → SSH deploy to VPS

## Prerequisites

- Ubuntu 22.04 or 24.04 VPS
- Domain on Cloudflare (proxy enabled, orange cloud)
- GitHub repo with Actions enabled (needs billing/credit card for private repos)
- SSH key pair for deployment

## Step 1: Initial VPS Setup

```bash
# Upload setup.sh to VPS and run it
scp deploy/setup.sh root@<VPS_IP>:/tmp/
ssh root@<VPS_IP> 'bash /tmp/setup.sh skvil.com'
```

This installs: Docker, Nginx, UFW (SSH + Cloudflare IPs only), creates `/opt/skvil-kedavra/` directories.

## Step 2: Cloudflare Origin Certificate

1. Cloudflare Dashboard → SSL/TLS → Origin Server → Create Certificate
2. Hostnames: `skvil.com, *.skvil.com`
3. Validity: 15 years
4. Copy certificate and private key to VPS:

```bash
ssh root@<VPS_IP>
cat > /etc/ssl/cloudflare/origin.pem << 'EOF'
<paste certificate>
EOF

cat > /etc/ssl/cloudflare/origin-key.pem << 'EOF'
<paste private key>
EOF

chmod 600 /etc/ssl/cloudflare/origin-key.pem
```

## Step 3: Cloudflare DNS Settings

- **SSL/TLS mode**: Full (Strict)
- **DNS A record**: `skvil.com` → `<VPS_IP>` (Proxy: ON)
- **DNS A record**: `www.skvil.com` → `<VPS_IP>` (Proxy: ON)

## Step 4: Environment Configuration

```bash
ssh root@<VPS_IP>

# Generate admin secret for API key creation
ADMIN_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
echo "SKVIL_KEDAVRA_ADMIN_SECRET=$ADMIN_SECRET" > /opt/skvil-kedavra/.env
chmod 600 /opt/skvil-kedavra/.env
echo "Admin secret: $ADMIN_SECRET (save this)"
```

## Step 5: Deploy Application

### Option A: CI/CD (recommended)

Configure GitHub Secrets:

| Secret | Value |
|--------|-------|
| `VPS_HOST` | VPS IP address |
| `VPS_SSH_KEY` | ed25519 private key (full content) |

Push to main branch. The workflow will:
1. Lint (ruff check + format)
2. Build Docker image → push to GHCR
3. SSH to VPS → pull image → restart container

### Option B: Manual Deploy

```bash
# On VPS
cd /opt/skvil-kedavra/repo
git pull origin main
docker compose -f deploy/docker-compose.prod.yml up -d --build
cp docs/index.html /var/www/skvil-kedavra/index.html
cp deploy/nginx.conf /etc/nginx/sites-available/skvil-kedavra
sed -i 's/{{DOMAIN}}/skvil.com/g' /etc/nginx/sites-available/skvil-kedavra
ln -sf /etc/nginx/sites-available/skvil-kedavra /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
```

## Step 6: Post-Deploy Verification

```bash
# Health check (local)
curl -sf http://localhost:8000/health

# Health check (external, through Cloudflare)
curl -sf https://skvil.com/health

# Test Host header rejection (should return empty response)
curl -sI -H 'Host: evil.com' https://skvil.com/ --resolve skvil.com:443:<VPS_IP>

# Test API endpoint
curl -X POST https://skvil.com/keys \
  -H "Content-Type: application/json" \
  -H "X-Admin-Secret: <your-admin-secret>" \
  -d '{"tier": "free"}'
```

## Step 7: Backup Cron

```bash
crontab -e
# Add:
0 3 * * * /opt/skvil-kedavra/repo/deploy/backup.sh >> /opt/skvil-kedavra/backups/cron.log 2>&1
```

## Security Hardening Checklist

### SSH
- [x] Password auth disabled (`PasswordAuthentication no`)
- [x] Root login key-only (`PermitRootLogin prohibit-password`)

### Firewall (UFW)
- [x] Default deny incoming
- [x] SSH (22) from anywhere
- [x] HTTP/HTTPS (80, 443) only from Cloudflare IP ranges
- [x] No other ports open

### Docker
- [x] skvil-kedavra-api bound to `127.0.0.1:8000` (not exposed to internet)
- [x] All other Docker containers bound to `127.0.0.1` (Docker bypasses UFW via iptables)
- [x] Memory limit: 512MB, CPU limit: 1.0

### Nginx
- [x] Default server block rejects unknown Host headers (returns 444)
- [x] `server_tokens off` (no version disclosure)
- [x] TLS 1.2+ only, strong cipher suite (ECDHE + AES-GCM/CHACHA20)
- [x] Security headers: X-Frame-Options, X-Content-Type-Options, HSTS (preload), CSP, Permissions-Policy
- [x] `X-XSS-Protection: 0` (deprecated XSS Auditor disabled)
- [x] Dotfile access blocked (`location ~ /\.`)
- [x] Rate limiting: 10r/s with burst per endpoint
- [x] `proxy_hide_header` strips upstream Server/X-Powered-By
- [x] HTTP → HTTPS redirect uses hardcoded domain (no open redirect via $host)
- [x] `/docs`, `/redoc`, `/openapi.json` return 404

### Cloudflare
- [x] SSL mode: Full (Strict)
- [x] Origin Certificate (15-year validity, no auto-renewal)
- [x] `real_ip_header CF-Connecting-IP` with all CF ranges
- [x] DNS Proxy ON (orange cloud) — origin IP hidden

### CI/CD
- [x] GitHub Actions pinned to commit SHA (supply chain protection)
- [x] GHCR token used only for pull, `docker logout` after deploy
- [x] Lint step runs on all PRs before merge

## Directory Layout (VPS)

```
/opt/skvil-kedavra/
  .env                    # SKVIL_KEDAVRA_ADMIN_SECRET
  data/
    skvil-kedavra.db             # SQLite database
  backups/
    skvil-kedavra-*.db.gz        # Daily backups (30-day rotation)
    cron.log
  repo/                   # Git repo clone (for manual deploy)

/var/www/skvil-kedavra/
  index.html              # Landing page

/etc/ssl/cloudflare/
  origin.pem              # Cloudflare Origin Certificate
  origin-key.pem          # Private key (chmod 600)

/etc/nginx/
  nginx.conf              # Global config (server_tokens off, TLS 1.2+)
  sites-available/skvil-kedavra   # Skvil vhost
  sites-enabled/skvil-kedavra     # Symlink
```

## Scaling Notes

Current setup is single-VPS. To scale:

1. **API layer**: Deploy additional VPS instances, add to Cloudflare load balancer
2. **Database**: Migrate from SQLite to PostgreSQL when concurrency exceeds single-writer limits
3. **Container registry**: GHCR is already centralized; new VPS just needs `docker pull`
4. **Config management**: Consider Ansible playbook based on this guide for multi-VPS provisioning
