#!/bin/bash
# Entry point: prepares the home folder, then starts the worker or waits for logins.
set -euo pipefail
umask 077
d=/ev/.config/claude-denetim; k=/opt/isci/uzak-isci
mkdir -p "$d"/accounts/{02,03,04,06,07} "$d/codex-accounts/02" "$d/agy-hesaplar/yonetim/.gemini" /ev/.local/bin /ev/.gemini/bin /ev/.config/gh
ln -sfn "$k/gitconfig" /ev/.gitconfig
ln -sfn "$k/codex-02.sh" "$d/codex-02.sh"
ln -sfn /usr/local/bin/claude /ev/.local/bin/claude
ln -sfn /usr/bin/gh /ev/.local/bin/gh
ln -sfn /usr/local/bin/agy /ev/.gemini/bin/agy
for h in 02 03 04 06 07; do ln -sfn "$k/talimat.md" "$d/accounts/$h/CLAUDE.md"; done
# No AI signature in commits and pull requests. The instructions alone did not prevent it.
for h in 02 03 04 06 07; do
  [ -e "$d/accounts/$h/settings.json" ] || echo '{"attribution":{"commit":"","pr":""}}' > "$d/accounts/$h/settings.json"
done
ln -sfn "$k/talimat.md" "$d/codex-accounts/02/AGENTS.md"
ln -sfn "$k/talimat.md" "$d/agy-hesaplar/yonetim/.gemini/GEMINI.md"
[ "${1:-isci}" = isci ] || exec "$@"
# A restarted container has no running agent, but its old PID may belong to another program now.
# A non-number keeps the "agent has finished" record without naming a process.
for f in "$TQ_CALISMA_KOK"/*/ajan.pid; do [ -e "$f" ] && echo bitti > "$f"; done
exec /opt/venv/bin/python -I /opt/isci/isci/isci_calistir.py
