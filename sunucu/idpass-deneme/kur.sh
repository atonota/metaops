#!/usr/bin/env bash
# idpass deneme ortamını b3d'de kurar ya da günceller (IP-B58, IP-B37).
# Betiği root çalıştırır: sudo /opt/idpass-deneme/kur.sh
# Canlı ortama dokunmaz. Canlı sır dosyasını ve canlı birimi okumaz.
set -euo pipefail
cd /opt/idpass-deneme
umask 077

# 1. Sır dosyası yoksa yeni deneme değerleriyle üretilir. Var olan dosya korunur.
if [ ! -f secret.env ]; then
  sed -e "s/^KC_DB_PASSWORD=.*/KC_DB_PASSWORD=$(openssl rand -hex 24)/" \
      -e "s/^KC_ADMIN_PASSWORD=.*/KC_ADMIN_PASSWORD=$(openssl rand -hex 24)/" \
      -e "s/^DENEME_PAROLA=.*/DENEME_PAROLA=$(openssl rand -hex 12)/" secret.env.example > secret.env
  chmod 600 secret.env
fi
ln -sf secret.env .env
set -a; . ./secret.env; set +a

# 2. Ölçüm ayarı çalışan sürümü taşır.
sed "s/__IDPASS_REV__/${IDPASS_REV}/" izleme/prometheus.yml.sablon > izleme/prometheus.yml
chmod 644 izleme/prometheus.yml izleme/kurallar.yml izleme/alertmanager.yml

# 3. Servisler açılır.
docker compose --project-directory /opt/idpass-deneme up -d
for i in $(seq 1 60); do
  curl -fsS -o /dev/null http://127.0.0.1:18190/realms/platform/.well-known/openid-configuration 2>/dev/null && break
  sleep 2
done

# 4. Realm ayarı: e-posta Mailpit'e gider, kayıt açıktır, uydurma bir deneme hesabı vardır.
docker exec -i -e DENEME_KULLANICI -e DENEME_PAROLA idpass-deneme-keycloak-1 sh -s <<'IC'
set -e
kc=/opt/keycloak/bin/kcadm.sh
cfg=$(mktemp)
trap 'rm -f "$cfg"' EXIT
KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" $kc config credentials --config "$cfg" \
  --server http://localhost:8080 --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null
echo '{"smtpServer": {"host": "mailpit", "port": "1025", "from": "no-reply@deneme.test", "fromDisplayName": "idpass deneme", "auth": "false", "ssl": "false", "starttls": "false"}}' |
  $kc update realms/platform --config "$cfg" -f -
$kc update realms/platform --config "$cfg" -s registrationAllowed=true -s resetPasswordAllowed=true -s verifyEmail=true
if [ -z "$($kc get users -r platform --config "$cfg" -q exact=true -q username="$DENEME_KULLANICI" --fields id)" ] ||
   [ "$($kc get users -r platform --config "$cfg" -q exact=true -q username="$DENEME_KULLANICI" --fields id)" = "[ ]" ]; then
  $kc create users -r platform --config "$cfg" -s username="$DENEME_KULLANICI" -s email="$DENEME_KULLANICI" \
    -s emailVerified=true -s enabled=true -s firstName=Deneme -s lastName=Hesap >/dev/null
fi
$kc set-password -r platform --config "$cfg" --username "$DENEME_KULLANICI" --new-password "$DENEME_PAROLA"
$kc get realms/platform --config "$cfg" --fields registrationAllowed,verifyEmail,smtpServer\(host\)
IC

# 5. Adresler yalnız Tailscale ağına açılır: giriş 8447, posta kutusu 8448.
tailscale serve --bg --https=8447 http://127.0.0.1:18190 >/dev/null
tailscale serve --bg --https=8448 http://127.0.0.1:18025 >/dev/null

# 6. Sürüm kaydı. Kayıtta sır yoktur.
{
  aylar=(Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık)
  gunler=(Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar)
  echo "kurulum: $(date +%-d) ${aylar[$(( $(date +%-m) - 1 ))]} $(date +%Y) ${gunler[$(( $(date +%u) - 1 ))]} günü"
  echo "keycloak_imaji: idpass-pass:${IDPASS_REV}"
  echo "keycloak_imaj_kimligi: $(docker image inspect --format '{{.Id}}' "idpass-pass:${IDPASS_REV}")"
  for i in postgres:17-alpine axllent/mailpit:v1.27 prom/prometheus:v3.5.0 prom/alertmanager:v0.28.1; do
    echo "imaj: $i $(docker image inspect --format '{{index .RepoDigests 0}}' "$i" 2>/dev/null || echo yerel)"
  done
} > surum-kaydi.txt
chmod 644 surum-kaydi.txt
cat surum-kaydi.txt
