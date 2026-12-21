set -e
dnf -y -q install 'dnf-command(copr)' >/dev/null
dnf -y -q copr enable @caddy/caddy >/dev/null
dnf -y -q install caddy >/dev/null
mkdir -p /var/www/dashboard
[ -f /var/www/dashboard/index.html ] || echo '<!doctype html><meta charset=utf-8><title>everton</title><p>everton.cloud ready</p>' > /var/www/dashboard/index.html
cat > /etc/caddy/Caddyfile <<'C'
everton.cloud {
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options nosniff
		X-Frame-Options DENY
		Referrer-Policy strict-origin-when-cross-origin
		Permissions-Policy "geolocation=(), camera=(), microphone=()"
		Content-Security-Policy "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'"
		-Server
	}
	# step 3 replaces this with: reverse_proxy 127.0.0.1:<dashboard port>
	root * /var/www/dashboard
	file_server
	log {
		output stderr
	}
}
C
caddy validate --config /etc/caddy/Caddyfile
systemctl enable --now caddy
systemctl is-active caddy
caddy version
