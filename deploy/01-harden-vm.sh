set -e
# firewalld: tailscale0 trusted, public only http/https
dnf -y -q install firewalld >/dev/null
dnf -y -q install https://dl.fedoraproject.org/pub/epel/epel-release-latest-8.noarch.rpm >/dev/null
systemctl enable --now firewalld
firewall-cmd --permanent --zone=trusted --add-interface=tailscale0
firewall-cmd --permanent --zone=public --remove-service=ssh || true
firewall-cmd --permanent --zone=public --remove-service=cockpit || true
firewall-cmd --permanent --zone=public --remove-service=dhcpv6-client || true
firewall-cmd --permanent --zone=public --add-service=http --add-service=https
firewall-cmd --reload
# sshd: key only
cp -n /etc/ssh/sshd_config /etc/ssh/sshd_config.bak
sed -i -E 's/^#?PasswordAuthentication .*/PasswordAuthentication no/; s/^#?PermitRootLogin .*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config
sshd -t
systemctl reload sshd
# fail2ban + auto security updates
dnf -y -q install fail2ban dnf-automatic >/dev/null
cat > /etc/fail2ban/jail.local <<J
[DEFAULT]
bantime = 1h
findtime = 10m
maxretry = 5
ignoreip = 127.0.0.1/8 100.64.0.0/10
[sshd]
enabled = true
J
systemctl enable --now fail2ban
sed -i 's/^upgrade_type.*/upgrade_type = security/; s/^apply_updates.*/apply_updates = yes/' /etc/dnf/automatic.conf
systemctl enable --now dnf-automatic.timer
systemctl disable --now rpcbind rpcbind.socket 2>/dev/null || true
echo DONE
firewall-cmd --get-active-zones; firewall-cmd --zone=public --list-services
systemctl is-active firewalld fail2ban sshd
