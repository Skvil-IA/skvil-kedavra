#!/usr/bin/env bash
# Skvil VPS Setup — Ubuntu 24.04
# Cloudflare Proxy + Full SSL (Origin Certificate)
# Run as root: sudo bash setup.sh <domain>
set -euo pipefail

DOMAIN="${1:-skvil.com}"
APP_USER="skvil-kedavra"
APP_DIR="/opt/skvil-kedavra"
SSL_DIR="/etc/ssl/cloudflare"

echo "=== Skvil VPS Setup ==="
echo "Domain: $DOMAIN"
echo ""

# --- System updates ---
echo "[1/6] Updating system..."
apt-get update -qq
apt-get upgrade -y -qq

# --- Docker ---
echo "[2/6] Installing Docker..."
if ! command -v docker &> /dev/null; then
    apt-get install -y -qq ca-certificates curl
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
      https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
      > /etc/apt/sources.list.d/docker.list
    apt-get update -qq
    apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
else
    echo "  Docker already installed"
fi

# --- Nginx ---
echo "[3/6] Installing Nginx..."
apt-get install -y -qq nginx
systemctl enable nginx

# --- App user and directories ---
echo "[4/6] Creating app user and directories..."
id "$APP_USER" &>/dev/null || useradd -r -m -s /bin/bash "$APP_USER"
mkdir -p "$APP_DIR"/{data,backups,repo}
mkdir -p /var/www/skvil-kedavra
mkdir -p "$SSL_DIR"
chmod 700 "$SSL_DIR"
chown -R "$APP_USER":"$APP_USER" "$APP_DIR"
usermod -aG docker "$APP_USER"

# --- Firewall (restrict HTTP/HTTPS to Cloudflare IPs) ---
echo "[5/6] Configuring firewall..."
apt-get install -y -qq ufw
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp  # SSH

# Cloudflare IPv4 ranges — https://www.cloudflare.com/ips-v4
CF_IPV4=(
    173.245.48.0/20
    103.21.244.0/22
    103.22.200.0/22
    103.31.4.0/22
    141.101.64.0/18
    108.162.192.0/18
    190.93.240.0/20
    188.114.96.0/20
    197.234.240.0/22
    198.41.128.0/17
    162.158.0.0/15
    104.16.0.0/13
    104.24.0.0/14
    172.64.0.0/13
    131.0.72.0/22
)

# Cloudflare IPv6 ranges — https://www.cloudflare.com/ips-v6
CF_IPV6=(
    2400:cb00::/32
    2606:4700::/32
    2803:f800::/32
    2405:b500::/32
    2405:8100::/32
    2a06:98c0::/29
    2c0f:f248::/32
)

echo "  Adding Cloudflare IPv4 ranges..."
for ip in "${CF_IPV4[@]}"; do
    ufw allow from "$ip" to any port 80,443 proto tcp comment "Cloudflare" 2>/dev/null || true
done

echo "  Adding Cloudflare IPv6 ranges..."
for ip in "${CF_IPV6[@]}"; do
    ufw allow from "$ip" to any port 80,443 proto tcp comment "Cloudflare" 2>/dev/null || true
done

ufw --force enable

# --- Nginx placeholder ---
echo "[6/6] Setting up Nginx placeholder..."
cat > /etc/nginx/sites-available/skvil-kedavra << 'NGINX_TEMP'
server {
    listen 80 default_server;
    location / {
        return 200 'skvil-kedavra setup in progress';
        add_header Content-Type text/plain;
    }
}
NGINX_TEMP

ln -sf /etc/nginx/sites-available/skvil-kedavra /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo "  1. Cloudflare Dashboard → SSL → Origin Server → Create Certificate"
echo "     Save the certificate and key to:"
echo "       $SSL_DIR/origin.pem"
echo "       $SSL_DIR/origin-key.pem"
echo "  2. Set permissions: chmod 600 $SSL_DIR/origin-key.pem"
echo "  3. Cloudflare DNS: A record → $(curl -s https://ifconfig.me) (Proxy ON)"
echo "  4. Cloudflare SSL mode: Full (Strict)"
echo "  5. Clone repo to $APP_DIR/repo and run deploy.sh $DOMAIN"
echo "  6. Set admin secret: echo 'SKVIL_KEDAVRA_ADMIN_SECRET=<secret>' >> $APP_DIR/.env"
echo "  7. Cron backup: crontab -e → 0 3 * * * $APP_DIR/repo/deploy/backup.sh"
echo ""
