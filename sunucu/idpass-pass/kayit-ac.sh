#!/usr/bin/env bash
# Canlı realm'de kaydı ve parola sıfırlamayı açar. Keycloak yeniden başlamaz.
# İki özellik de e-posta ister. Bu yüzden betik önce e-posta ayarını denetler.
# E-posta ayarı yoksa betik hiçbir şeyi değiştirmeden durur.
# Kullanım: sudo ./kayit-ac.sh
set -euo pipefail
KC_CONTAINER="${KC_CONTAINER:-idpass-pass-keycloak-1}"

docker exec "$KC_CONTAINER" sh -c '
  set -e
  kc=/opt/keycloak/bin/kcadm.sh
  cfg=$(mktemp)
  trap "rm -f \"$cfg\"" EXIT
  KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" $kc config credentials \
    --config "$cfg" --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null
  if ! $kc get realms/platform --config "$cfg" --fields "smtpServer(host)" | grep -q "\"host\""; then
    echo "E-posta ayarı yok. Önce smtp-ayarla.sh betiğini çalıştırın." >&2
    exit 1
  fi
  $kc update realms/platform --config "$cfg" \
    -s registrationAllowed=true -s resetPasswordAllowed=true -s verifyEmail=true
  $kc get realms/platform --config "$cfg" \
    --fields registrationAllowed,resetPasswordAllowed,verifyEmail
'
