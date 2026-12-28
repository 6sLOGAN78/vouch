#!/usr/bin/env bash
# Runs on your computer: deploy/deploy.sh <user@server> <hostname>. Sends only committed files.
set -euo pipefail
server="$1" host="$2"
cd "$(dirname "$0")/.."
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
git archive --format=tar.gz -o "$work/vouch.tar.gz" HEAD \
  pyproject.toml uv.lock README.md src agents attacks examples recordings web/out
cp deploy/setup.sh deploy/Caddyfile deploy/vouch.service "$work"
ssh "$server" 'mkdir -p ~/vouch-deploy'
scp -q "$work"/* "$server:vouch-deploy/"
ssh "$server" "sudo bash ~/vouch-deploy/setup.sh $host ~/vouch-deploy/vouch.tar.gz"
