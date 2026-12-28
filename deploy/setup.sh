#!/usr/bin/env bash
# Runs on a new Ubuntu 24.04 server, as root: setup.sh <hostname> <vouch.tar.gz>
# Safe to run again to update. It keeps /opt/vouch/data. No secret is needed: the demo uses recorded AI replies.
set -euo pipefail
host="$1" code="$(realpath "$2")"
[[ "$host" =~ ^[a-z0-9.-]+$ ]] || { echo "The hostname looks wrong: $host"; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
export DEBIAN_FRONTEND=noninteractive

if ss -ltnpH '( sport = :80 or sport = :443 )' | grep -qv caddy; then
  echo "Another program already uses port 80 or 443. Use a new server."; exit 1
fi
apt-get update -q
apt-get install -yq caddy python3.12-venv
id vouch &>/dev/null || useradd --system --home-dir /opt/vouch --shell /usr/sbin/nologin vouch

systemctl stop vouch 2>/dev/null || true
install -d /opt/vouch
install -d -o vouch -g vouch -m 700 /opt/vouch/data
tar -xzf "$code" -C /opt/vouch --no-same-owner
python3.12 -m venv /opt/vouch/.tools
/opt/vouch/.tools/bin/pip install -q uv
(cd /opt/vouch && .tools/bin/uv sync --frozen --no-dev --extra google --extra traces --python /usr/bin/python3.12)

sed "s/HOSTNAME/$host/" "$here/vouch.service" > /etc/systemd/system/vouch.service
sed "s/^HOSTNAME/$host/" "$here/Caddyfile" > /etc/caddy/Caddyfile
systemctl daemon-reload
systemctl enable -q vouch caddy
systemctl restart vouch
systemctl reload-or-restart caddy

for _ in $(seq 60); do
  if curl -fsS -m 2 http://127.0.0.1:8000/readyz >/dev/null 2>&1; then echo "Vouch is running."; exit 0; fi
  sleep 1
done
echo "Vouch did not start:"; journalctl -u vouch -n 30 --no-pager; exit 1
