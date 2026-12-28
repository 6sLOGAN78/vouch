#!/usr/bin/env bash
# Runs on your computer: deploy/keys.sh <user@server>. Sends the optional service keys in .env and restarts Vouch.
# The AI key is never sent. If Vouch does not start with the new keys, the old ones come back.
set -euo pipefail
server="$1"
cd "$(dirname "$0")/.."
keys="$(grep -E '^(VOUCH_GOOGLE_CLIENT_(ID|SECRET)|LANGFUSE_(HOST|PUBLIC_KEY|SECRET_KEY)|RESEND_(API_KEY|WEBHOOK_SECRET)|VOUCH_MAIL_(FROM|DAILY_LIMIT)|STRIPE_(SECRET_KEY|WEBHOOK_SECRET|PUBLISHABLE_KEY))=.' .env || true)"
[ -n "$keys" ] || { echo "No service keys in .env yet."; exit 1; }
echo "Sending:"; cut -d= -f1 <<<"$keys"
ssh "$server" 'sudo bash -c '\''
  set -u; cd /opt/vouch; umask 077
  cat > .env.new; chown root:vouch .env.new; chmod 640 .env.new
  [ -f .env ] && cp -p .env .env.old || rm -f .env.old
  mv .env.new .env
  ready() { systemctl restart vouch; for _ in $(seq 60); do curl -fsS -m 2 http://127.0.0.1:8000/readyz >/dev/null 2>&1 && return 0; sleep 1; done; return 1; }
  if ready; then rm -f .env.old; echo "Vouch is running with the new keys."; exit 0; fi
  echo "Vouch did not start with these keys, so the old ones are back."
  if [ -f .env.old ]; then mv .env.old .env; else rm -f .env; fi
  ready; exit 1
'\''' <<<"$keys"
