#!/bin/sh
# Starts Codex with account 02 only, after the subscription quota check passes.
set -eu
root=/ev/.config/claude-denetim/codex-accounts/02
/usr/bin/python3 -I -B /opt/isci/uzak-isci/codex_kota.py --account 02 --output "$root/kota.json" --require-available
exec env -u OPENAI_API_KEY -u CODEX_API_KEY -u CODEX_ACCESS_TOKEN CODEX_HOME="$root" /usr/local/bin/codex "$@"
