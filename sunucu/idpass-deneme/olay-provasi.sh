#!/usr/bin/env bash
# IP-B63 olay müdahalesi provası. Yalnız deneme ortamında çalışır. Canlıya dokunmaz.
# Roller: destek sorumlusu, teknik sorumlu, veri sorumlusu. İletiler Mailpit deneme posta kutusuna gider.
# Kullanım: sudo /opt/idpass-deneme/olay-provasi.sh A   ya da   B
set -euo pipefail
cd /opt/idpass-deneme
set -a; . ./secret.env; set +a
KC=idpass-deneme-keycloak-1
MP=idpass-deneme-mailpit-1
saat() { date -u +%H:%M:%S; }
kayit() { echo "$(saat) | $*" | tee -a "olay-kaydi-$SENARYO.txt"; }
ilet() { # gönderen alıcı konu metin
  printf 'From: %s\nTo: %s\nSubject: %s\n\n%s\n' "$1" "$2" "$3" "$4" | docker exec -i "$MP" /mailpit sendmail -S localhost:1025 -f "$1" "$2"
  kayit "ileti: $1 -> $2: $3"
}
kcadm() {
  docker exec -i "$KC" sh -c 'cfg=/tmp/prova.cfg; KC_CLI_PASSWORD="$KC_BOOTSTRAP_ADMIN_PASSWORD" /opt/keycloak/bin/kcadm.sh config credentials --config $cfg --server http://localhost:8080 --realm master --user "$KC_BOOTSTRAP_ADMIN_USERNAME" >/dev/null && /opt/keycloak/bin/kcadm.sh "$@" --config $cfg' sh "$@"
}
DESTEK=destek@deneme.test; TEKNIK=teknik@deneme.test; VERI=veri@deneme.test; MUSTERI="$DENEME_KULLANICI"
SENARYO="${1:?A ya da B yazın}"
: > "olay-kaydi-$SENARYO.txt"
uid=$(kcadm get users -r platform -q exact=true -q username="$MUSTERI" --fields id | sed -n 's/.*"id" : "\(.*\)".*/\1/p')

if [ "$SENARYO" = A ]; then
  kayit "hazırlık: teknik sorumlu e-posta sunucusunu bozuyor (host=posta-yok)"
  kcadm update realms/platform -s 'smtpServer.host=posta-yok' >/dev/null
  kayit "müşteri parola sıfırlama e-postası istiyor"
  kcadm update users/$uid/execute-actions-email -r platform -b '["UPDATE_PASSWORD"]' >/dev/null 2>&1 && kayit "e-posta gitti (beklenmeyen)" || kayit "e-posta gönderilemedi (beklenen arıza)"
  ilet "$MUSTERI" "$DESTEK" "Doğrulama e-postası gelmedi" "Parola sıfırlama e-postası gelmedi."
  kayit "destek sorumlusu olay kaydını açtı: doğrulama e-postaları gitmiyor"
  ilet "$DESTEK" "$TEKNIK" "OLAY A: e-postalar gitmiyor" "Müşteri parola sıfırlama e-postası almadı. Olay kaydı açıldı."
  hata=$(docker logs --since 5m "$KC" 2>&1 | grep -iE "Failed to send email|EmailException|posta-yok" | tail -1 | cut -c1-200)
  kayit "teknik sorumlu Keycloak günlüğünde hatayı buldu: ${hata:-bulunamadı}"
  ilet "$TEKNIK" "$VERI" "OLAY A: bilgi" "E-posta gönderimi durdu. Kişisel veri etkilenmedi. Bilginize."
  kcadm update realms/platform -s 'smtpServer.host=mailpit' >/dev/null
  kayit "teknik sorumlu e-posta sunucusunu düzeltti (host=mailpit)"
  kcadm update users/$uid/execute-actions-email -r platform -b '["UPDATE_PASSWORD"]' >/dev/null && kayit "deneme e-postası gönderildi: iyileşme" || kayit "deneme e-postası yine gitmedi"
  ilet "$DESTEK" "$MUSTERI" "Doğrulama e-postaları yeniden çalışıyor" "Doğrulama e-postaları kısa bir süre gönderilemedi. Sorunu giderdik. Yeni bir e-posta isteyebilirsiniz."
  kayit "destek sorumlusu müşteriye düzeltme iletisini gönderdi"
elif [ "$SENARYO" = B ]; then
  kayit "hazırlık: şüpheli bir yönetici hesabı açılıyor ve kullanıcı listesini dışa aktarıyor"
  SP=$(openssl rand -hex 16)
  kcadm delete clients/$(kcadm get clients -r platform -q clientId=supheli-istemci --fields id | sed -n 's/.*"id" : "\(.*\)".*/\1/p') -r platform >/dev/null 2>&1 || true
  kcadm create users -r master -s username=supheli-yonetici -s enabled=true >/dev/null 2>&1 || true
  kcadm set-password -r master --username supheli-yonetici --new-password "$SP" >/dev/null
  kcadm add-roles -r master --uusername supheli-yonetici --cclientid platform-realm --rolename view-users >/dev/null
  adet=$(docker exec -i -e SP="$SP" "$KC" sh -c 'cfg=/tmp/supheli.cfg; KC_CLI_PASSWORD="$SP" /opt/keycloak/bin/kcadm.sh config credentials --config $cfg --server http://localhost:8080 --realm master --user supheli-yonetici >/dev/null 2>&1 && /opt/keycloak/bin/kcadm.sh get users -r platform --config $cfg -q max=1000 -q briefRepresentation=true --fields username | grep -c "\"username\""; rm -f $cfg')
  if [ "${adet:-0}" -lt 1 ]; then kayit "HATA: dışa aktarım canlandırılamadı"; exit 1; fi
  kayit "dışa aktarım oldu: supheli-yonetici $adet kullanıcı kaydı okudu"
  kayit "teknik sorumlu olay kaydını açtı: beklenmeyen dışa aktarım"
  ilet "$TEKNIK" "$VERI" "OLAY B: beklenmeyen dışa aktarım" "Beklenmeyen bir dışa aktarım gördük. İlgili hesabın erişimini kapatıyoruz. Kararınızı bekliyoruz."
  sid=$(kcadm get users -r master -q exact=true -q username=supheli-yonetici --fields id | sed -n 's/.*"id" : "\(.*\)".*/\1/p')
  kcadm update users/$sid -r master -s enabled=false >/dev/null
  kayit "teknik sorumlu hesabın erişimini kapattı (enabled=false)"
  ret=$(docker exec -i -e SP="$SP" "$KC" sh -c 'cfg=/tmp/supheli.cfg; KC_CLI_PASSWORD="$SP" /opt/keycloak/bin/kcadm.sh config credentials --config $cfg --server http://localhost:8080 --realm master --user supheli-yonetici >/dev/null 2>&1 && echo giris-acik || echo giris-kapali; rm -f $cfg')
  unset SP
  kayit "kapatma denetimi: hesap yeniden giremiyor ($ret)"
  kayit "veri sorumlusu etkilenen veriyi yazdı: $adet uydurma deneme hesabı (kullanıcı adı). Gerçek kişi yok. Parola okunmadı."
  kayit "veri sorumlusu bildirim kararı: resmî makama bildirim gerekmez, çünkü veri uydurma deneme verisidir. Gerçek olayda 72 saat süresi işler."
  ilet "$VERI" "$DESTEK" "OLAY B: müşteri iletisi onaylandı" "Müşteriye bilgi verin. İleti onaylıdır."
  ilet "$DESTEK" "$MUSTERI" "Hesap verilerinizle ilgili bilgi" "Bir yönetici hesabının kullanıcı listesini okuduğunu gördük. Hesabın erişimini kapattık. Parola ve anahtar bilgileri okunmadı."
  kayit "destek sorumlusu müşteri iletisini veri sorumlusunun onayıyla gönderdi"
  kcadm delete users/$sid -r master >/dev/null && kayit "temizlik: şüpheli yönetici hesabı silindi"
fi
kayit "prova bitti"
