#!/bin/sh
# SPDX-License-Identifier: MIT
# Canlı "platform" realm dosyasını idpass deposundaki deneme realm'ından üretir.
# Deneme kullanıcıları, istemciler, dış sağlayıcılar, kurum dizini ve e-posta ayarı çıkarılır.
# Kayıt ve parola sıfırlama kapalı kalır, çünkü canlı e-posta ayarı henüz yok.
#   sh realm-uret.sh <idpass-deposu>/keycloak.json > realm/platform-realm.json
set -eu
test $# -eq 1 || { echo "kullanım: sh realm-uret.sh <keycloak.json>" >&2; exit 2; }
jq '
  .realm = "platform"
  | .displayName = "idpass"
  | del(.users, .clients, .identityProviders, .identityProviderMappers, .organizations, .groups, .smtpServer)
  | .organizationsEnabled = false
  | .registrationAllowed = false
  | .resetPasswordAllowed = false
  | .components |= del(."org.keycloak.storage.UserStorageProvider")
  | .roles |= {realm: .realm}
' "$1"
