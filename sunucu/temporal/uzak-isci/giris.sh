#!/bin/bash
# Walks the owner through each login once. A finished login is skipped on the next run.
# /ev/hesaplar.txt lists "<id> <address>"; the address is not a secret and stays on the server.
set -uo pipefail
umask 077
d=/ev/.config/claude-denetim; yasak=${YASAK_HESAP:?YASAK_HESAP ortam değişkeni boş}
adres() { awk -v h="$1" '$1==h{print $2}' /ev/hesaplar.txt; }
claude_kim() { CLAUDE_CONFIG_DIR="$d/accounts/$1" claude auth status 2>/dev/null | python3 -I -c 'import json,sys
try: x=json.load(sys.stdin)
except ValueError: x={}
print((x.get("email") or "bilinmiyor").lower() if x.get("loggedIn") else "")'; }
gh_kim() { gh api user --jq .login 2>/dev/null; }

echo "Kuyruk hesaplarına giriş: 1 GitHub, 5 Claude, 1 Antigravity. Açık olan hesap atlanır."
read -rp "Hazır olunca Enter tuşuna basın. " _
if [ "$(gh_kim)" != karacaismail ]; then
  printf '\n=== GitHub: karacaismail hesabı ===\n1. Aşağıda çıkan kodu kopyalayın.\n2. https://github.com/login/device adresini açın.\n3. karacaismail hesabıyla girin ve kodu yazın.\n\n'
  gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key --scopes workflow </dev/null
  [ "$(gh_kim)" = karacaismail ] || { gh auth logout --hostname github.com >/dev/null 2>&1; echo "GitHub girişi olmadı ya da başka hesapla yapıldı."; }
fi
for h in ${1:-02 03 04 06 07}; do
  a=$(adres "$h"); k=$(claude_kim "$h")
  [ -n "$k" ] && [ "$k" = "$a" ] && { echo "Claude $h zaten açık."; continue; }
  printf '\n=== Claude %s: %s ===\n1. Aşağıdaki adresi tarayıcıda açın.\n2. %s hesabıyla girin.\n3. Çıkan kodu buraya yapıştırın ve Enter tuşuna basın.\n\n' "$h" "$a" "$a"
  CLAUDE_CONFIG_DIR="$d/accounts/$h" claude auth login --claudeai --email "$a"
  k=$(claude_kim "$h")
  if [ "$k" = "$a" ] && [ "$k" != "$yasak" ]; then echo "Claude $h açıldı."
  else CLAUDE_CONFIG_DIR="$d/accounts/$h" claude auth logout >/dev/null 2>&1; echo "Claude $h açılmadı. Beklenen hesap $a idi. Betiği yeniden çalıştırınca bu adım tekrar gelir."; fi
done
if ! HOME="$d/agy-hesaplar/yonetim" timeout 90 agy -p "Yalnız tamam yaz." --model gemini-4-carbon-low </dev/null >/dev/null 2>&1; then
  a=$(adres agy); printf '\n=== Antigravity: %s ===\n1. Aşağıdaki adresi açın.\n2. %s hesabıyla girin.\n3. Çıkan kodu 60 saniye içinde buraya yapıştırın.\n\n' "$a" "$a"
  HOME="$d/agy-hesaplar/yonetim" agy -p "Yalnız tamam yaz." --model gemini-4-carbon-low
fi
if ! CODEX_HOME="$d/codex-accounts/02" codex login status >/dev/null 2>&1; then
  printf '\n=== Codex 02 ===\n1. Aşağıdaki adresi tarayıcıda açın.\n2. Codex 02 hesabıyla girin ve ekrandaki kodu yazın.\n\n'
  CODEX_HOME="$d/codex-accounts/02" codex login --device-auth
fi
printf '\n=== Sonuç ===\n'
CODEX_HOME="$d/codex-accounts/02" codex login status >/dev/null 2>&1 && echo "Codex 02: açık" || echo "Codex 02: giriş yok"
echo "GitHub: $(gh_kim)"
for h in 02 03 04 06 07; do k=$(claude_kim "$h"); echo "Claude $h: ${k:-giriş yok}"; done
