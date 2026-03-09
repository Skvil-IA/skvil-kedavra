#!/usr/bin/env bash
# Skvil Deploy — pull latest code and restart
# Cloudflare Proxy + Full SSL
set -euo pipefail

REPO_DIR="/opt/skvil-kedavra/repo"
DEPLOY_DIR="$REPO_DIR/deploy"
APP_DIR="/opt/skvil-kedavra"
DOMAIN="${1:-skvil.com}"

echo "=== Skvil Deploy ==="

# --- Verify Origin Certificate exists ---
if [ ! -f /etc/ssl/cloudflare/origin.pem ]; then
    echo "ERROR: Cloudflare Origin Certificate not found at /etc/ssl/cloudflare/origin.pem"
    echo "Create one at: Cloudflare Dashboard → SSL → Origin Server → Create Certificate"
    exit 1
fi

# --- Pull latest ---
echo "[1/5] Pulling latest code..."
cd "$REPO_DIR"
git pull origin main

# --- Load env file if exists ---
ENV_FILE="$APP_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
    echo "WARNING: No .env file at $ENV_FILE — create one with SKVIL_KEDAVRA_ADMIN_SECRET"
fi

# --- Build and restart container ---
echo "[2/5] Building and restarting API..."
docker compose -f "$DEPLOY_DIR/docker-compose.prod.yml" up -d --build

# --- Update landing page ---
echo "[3/5] Deploying landing page..."
cp "$REPO_DIR/docs/index.html" /var/www/skvil-kedavra/index.html

# --- Install nginx config ---
echo "[4/5] Updating Nginx config..."
cp "$DEPLOY_DIR/nginx.conf" /etc/nginx/sites-available/skvil-kedavra
sed -i "s/{{DOMAIN}}/$DOMAIN/g" /etc/nginx/sites-available/skvil-kedavra
ln -sf /etc/nginx/sites-available/skvil-kedavra /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# --- Health check ---
echo "[5/5] Health check..."
sleep 3
if curl -sf http://127.0.0.1:8000/health > /dev/null; then
    echo "API is healthy!"
else
    echo "WARNING: Health check failed — check logs: docker logs skvil-kedavra-api"
fi

echo ""
echo "=== Deploy complete ==="
echo "  API:     https://$DOMAIN/health"
echo "  Landing: https://$DOMAIN"
