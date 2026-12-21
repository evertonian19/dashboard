#!/usr/bin/env bash
# Run on the WSL machine (the one that owns the data). Sets up the backend here and the edge on the VM.
#   KEY=~/.ssh/evertonkey.pem VM=<VM tailscale ip> ./deploy/03-deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
KEY=${KEY:-$HOME/.ssh/evertonkey.pem}
VM=${VM:-100.81.195.22}
DOMAIN=${DOMAIN:-everton.cloud}
WSL_IP=$(tailscale ip -4 | head -1)
SSH="ssh -i $KEY -o BatchMode=yes root@$VM"

# ---- backend on this machine ------------------------------------------------
ENVF=$HOME/.config/dashboard-backend.env
mkdir -p "$HOME/.config/systemd/user"
if [ -f "$ENVF" ] && grep -q '^EDGE_TOKEN=' "$ENVF"; then
  TOKEN=$(grep '^EDGE_TOKEN=' "$ENVF" | cut -d= -f2-)
else
  TOKEN=$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')
fi
( umask 077; printf 'EDGE_TOKEN=%s\nEDGE_ALLOW=%s\nBIND_EXTRA=%s\n' "$TOKEN" "$VM" "$WSL_IP" > "$ENVF" )
cp deploy/dashboard-backend.service "$HOME/.config/systemd/user/dashboard.service"
systemctl --user daemon-reload
if ! systemctl --user is-active --quiet dashboard; then
  old=$(ss -tlnp 2>/dev/null | awk '$4=="127.0.0.1:8080"' | grep -o 'pid=[0-9]*' | cut -d= -f2 || true)
  [ -n "$old" ] && kill "$old" && sleep 1     # the hand-started copy; the unit takes over port 8080
fi
systemctl --user enable dashboard >/dev/null 2>&1
systemctl --user restart dashboard
sleep 2
systemctl --user is-active dashboard

# ---- edge on the VM ----------------------------------------------------------
$SSH 'dnf -y -q install python3.11 rsync >/dev/null; id dashboard >/dev/null 2>&1 || useradd -r -m -d /var/lib/dashboard -s /sbin/nologin dashboard; mkdir -p /opt/dashboard /var/lib/dashboard'
rsync -a --delete -e "ssh -i $KEY -o BatchMode=yes" \
  --exclude data --exclude tests --exclude backup-fm2 --exclude .git --exclude __pycache__ --exclude '*.log' --exclude scripts --exclude deploy \
  ./ "root@$VM:/opt/dashboard/"
scp -q -i "$KEY" deploy/dashboard-edge.service "root@$VM:/etc/systemd/system/dashboard-edge.service"
scp -q -i "$KEY" deploy/Caddyfile "root@$VM:/etc/caddy/Caddyfile"
$SSH "umask 077; printf 'HOST=127.0.0.1\nPORT=8080\nDASHBOARD_DATA=/var/lib/dashboard\nEDGE_UPSTREAM=http://$WSL_IP:8080\nEDGE_TOKEN=$TOKEN\nTOTP_ISSUER=$DOMAIN\n' > /etc/dashboard-edge.env; chown root:dashboard /etc/dashboard-edge.env; chmod 640 /etc/dashboard-edge.env
chown -R root:root /opt/dashboard; chown -R dashboard:dashboard /var/lib/dashboard
caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1 && echo caddy-config-ok
systemctl daemon-reload; systemctl enable dashboard-edge >/dev/null 2>&1; systemctl restart dashboard-edge; systemctl reload caddy || systemctl restart caddy
sleep 2; systemctl is-active dashboard-edge caddy"
echo "edge -> $WSL_IP:8080 ; domain $DOMAIN"
