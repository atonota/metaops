#!/usr/bin/env bash
# Realm'e e-posta (SMTP) ayarını işler. Keycloak yeniden başlamaz.
# Betik değerleri secret.env dosyasındaki SMTP_* satırlarından okur.
# Parola komut satırına yazılmaz. Ayar Keycloak'a standart girdiden gider.
# Kullanım: sudo ./smtp-ayarla.sh
set -euo pipefail
cd "$(dirname "$0")"

set -a
. ./secret.env
set +a

: "${SMTP_HOST:?secret.env içinde SMTP_HOST eksik}"
: "${SMTP_PORT:?secret.env içinde SMTP_PORT eksik}"
: "${SMTP_USER:?secret.env içinde SMTP_USER eksik}"
: "${SMTP_PASSWORD:?secret.env içinde SMTP_PASSWORD eksik}"
: "${SMTP_FROM:?secret.env içinde SMTP_FROM eksik}"

KC_CONTAINER="${KC_CONTAINER:-idpass-pass-keycloak-1}"

# 587 portu STARTTLS ister. 465 portu doğrudan TLS ister.
if [ "$SMTP_PORT" = "465" ]; then SMTP_SSL=true; SMTP_STARTTLS=false; else SMTP_SSL=false; SMTP_STARTTLS=true; fi
export SMTP_SSL SMTP_STARTTLS

jq -n '{smtpServer: {
  host: env.SMTP_HOST, port: env.SMTP_PORT,
  from: env.SMTP_FROM, fromDisplayName: (env.SMTP_FROM_NAME // "idpass"),
  auth: "true", user: env.SMTP_USER, password: env.SMTP_PASSWORD,
  ssl: env.SMTP_SSL, starttls: env.SMTP_STARTTLS}}' |
docker exec -i "$KC_CONTAINER" sh -c '
  set -e
  cfg=$(mktemp)
  trap "rm -f \"$cfg\"" EXIT
  KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" /opt/keycloak/bin/kcadm.sh config credentials \
    --config "$cfg" --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null
  /opt/keycloak/bin/kcadm.sh update realms/platform --config "$cfg" -f -
  /opt/keycloak/bin/kcadm.sh get realms/platform --config "$cfg" \
    --fields smtpServer\(host,port,from,starttls,ssl,auth\)
'
