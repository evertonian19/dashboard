#!/usr/bin/env bash
# Run on the VM as root, after `cloudflared tunnel login` (browser approval) and with the domain active on Cloudflare.
# The VM then needs no public IP and no open 80/443: cloudflared dials out and Cloudflare serves HTTPS.
set -euo pipefail
DOMAIN=${DOMAIN:-everton.cloud}
NAME=${NAME:-everton-dash}
dnf -y -q install https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-x86_64.rpm
cloudflared tunnel create "$NAME"
ID=$(cloudflared tunnel list | awk -v n="$NAME" '$2==n{print $1}')
cloudflared tunnel route dns "$NAME" "$DOMAIN"
cloudflared tunnel route dns "$NAME" "www.$DOMAIN"
mkdir -p /etc/cloudflared && cp "/root/.cloudflared/$ID.json" /etc/cloudflared/ && chmod 600 "/etc/cloudflared/$ID.json"
cat > /etc/cloudflared/config.yml <<C
tunnel: $ID
credentials-file: /etc/cloudflared/$ID.json
ingress:
  - hostname: $DOMAIN
    service: http://127.0.0.1:8080
  - hostname: www.$DOMAIN
    service: http://127.0.0.1:8080
  - service: http_status:404
C
cloudflared --config /etc/cloudflared/config.yml service install
systemctl enable --now cloudflared
