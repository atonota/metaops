#!/usr/bin/env bash
# Realm'in e-posta ayarını gerçek bir gönderimle dener.
# Betik geçici bir deneme kullanıcısı açar ve ona "e-postanızı doğrulayın" iletisi yollar.
# Sonra deneme kullanıcısını siler. Keycloak yeniden başlamaz.
# Kullanım: sudo ./smtp-dene.sh alici@ornek.test
set -euo pipefail
ALICI="${1:?Alıcı adresini yazın. Örnek: ./smtp-dene.sh alici@ornek.test}"
KC_CONTAINER="${KC_CONTAINER:-idpass-pass-keycloak-1}"

docker exec -e ALICI="$ALICI" "$KC_CONTAINER" sh -c '
  set -e
  kc=/opt/keycloak/bin/kcadm.sh
  cfg=$(mktemp)
  trap "rm -f \"$cfg\"" EXIT
  KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" $kc config credentials \
    --config "$cfg" --server http://localhost:8080 --realm master \
    --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null
  ad="smtp-deneme-$(date +%s)"
  id=$($kc create users -r platform --config "$cfg" -i \
    -s username="$ad" -s email="$ALICI" -s enabled=true -s emailVerified=false)
  sonuc=0
  $kc update "users/$id/execute-actions-email" -r platform --config "$cfg" \
    -b "[\"VERIFY_EMAIL\"]" || sonuc=$?
  $kc delete "users/$id" -r platform --config "$cfg"
  if [ "$sonuc" -eq 0 ]; then echo "E-posta gönderildi: $ALICI"; else echo "E-posta gönderilemedi." >&2; fi
  exit "$sonuc"
'
