#!/usr/bin/env bash
# Canlı realm'de güvenlik bildirimi e-postalarını açar. Keycloak yeniden başlamaz.
# Betik Keycloak'ın "email" olay dinleyicisini ekler. Var olan dinleyiciler kalır.
# Kullanıcı parolasını ya da giriş yöntemini değiştirince e-posta alır.
# Hatalı giriş e-postası gitmez. Bunu compose.yaml içindeki ayar sağlar.
# Ayar ya da e-posta yoksa betik hiçbir şeyi değiştirmeden durur.
# Kullanım: sudo ./bildirim-ac.sh
set -euo pipefail
KC_CONTAINER="${KC_CONTAINER:-idpass-pass-keycloak-1}"

# kcadm komutunu Keycloak container'ında yönetici olarak çalıştırır.
kc() {
  docker exec -i "$KC_CONTAINER" sh -c '
    set -e
    cfg=$(mktemp)
    trap "rm -f \"$cfg\"" EXIT
    KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" /opt/keycloak/bin/kcadm.sh config credentials \
      --config "$cfg" --server http://localhost:8080 --realm master \
      --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null 2>&1
    /opt/keycloak/bin/kcadm.sh "$@" --config "$cfg"
  ' sh "$@"
}

if ! docker exec "$KC_CONTAINER" printenv KC_SPI_EVENTS_LISTENER__EMAIL__EXCLUDE_EVENTS | tr "," "\n" | grep -qx LOGIN_ERROR; then
  echo "Hatalı giriş e-postası kapalı değil. Önce compose.yaml dosyasını güncelleyin ve Keycloak'ı yeniden açın." >&2
  exit 1
fi
if ! kc get realms/platform --fields "smtpServer(host)" | grep -q '"host"'; then
  echo "E-posta ayarı yok. Önce smtp-ayarla.sh betiğini çalıştırın." >&2
  exit 1
fi

simdiki=$(kc get realms/platform --fields eventsListeners)
yeni=$(printf '%s' "$simdiki" | jq -c '(.eventsListeners // []) as $l
  | {eventsListeners: (if ($l | index("email")) then $l else $l + ["email"] end)}')
printf '%s' "$yeni" | kc update realms/platform -f -
kc get realms/platform --fields eventsListeners
