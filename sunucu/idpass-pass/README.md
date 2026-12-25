# idpass giriş sunucusu: pass.idpass.dev

Bu klasör idpass'in canlı giriş sunucusunu anlatır. Giriş sunucusu Keycloak'tır. Keycloak, kullanıcı girişini yöneten açık kaynak bir programdır.

Sunucu b3d makinesinde çalışır. Proje sahibi bu kurulumu 24 Aralık 2026 Perşembe günü onayladı.

## Adresler

| Ne | Adres | Kim açabilir? |
| --- | --- | --- |
| Uygulamaların bağlanacağı adres | `https://pass.idpass.dev/realms/platform` | Herkes |
| Yönetim ekranı | `https://b3d.tail943ef4.ts.net:8446` | Yalnız Tailscale ağındaki cihazlar |

Uygulamalar şu belgeyi okur: `https://pass.idpass.dev/realms/platform/.well-known/openid-configuration`.

## Parçalar

| Dosya | Ne işe yarar? | Sunucudaki yeri |
| --- | --- | --- |
| `compose.yaml` | Keycloak ile PostgreSQL veritabanını başlatır. | `/opt/idpass-pass/compose.yaml` |
| `realm/platform-realm.json` | Canlı giriş ayarlarını taşır. | `/opt/idpass-pass/realm/` |
| `realm-uret.sh` | Realm dosyasını idpass deposundan üretir. | Yalnız depoda |
| `caddy/pass.idpass.dev.caddy` | Herkese açık adresi Keycloak'a bağlar. | `/etc/caddy/sites/` |
| `secret.env.example` | Sır dosyasının örneğidir. | `/opt/idpass-pass/secret.env` |
| `smtp-ayarla.sh` | E-posta ayarını canlı realm'e yazar. | `/opt/idpass-pass/` |
| `smtp-dene.sh` | Bir deneme e-postası gönderir. | `/opt/idpass-pass/` |
| `kayit-ac.sh` | Kaydı ve parola sıfırlamayı açar. | `/opt/idpass-pass/` |
| `bildirim-ac.sh` | Güvenlik bildirimi e-postalarını açar. | `/opt/idpass-pass/` |

Realm, giriş ayarlarının durduğu bölümdür. Canlı realm'ın adı `platform` olur.

## Güvenlik sınırları

- Keycloak yalnız `127.0.0.1:18180` adresini dinler. Dışarıdan doğrudan erişilemez.
- Herkese açık trafik b3d'deki Caddy üzerinden gelir.
- Caddy şu yolları dışarıya 404 ile kapatır: `/admin`, `/realms/master`, `/metrics` ve `/health`.
- Yönetim ekranı Tailscale üzerinden açılır. Bu ayarı `tailscale serve` komutu yapar.
- Realm dosyasında deneme kullanıcısı, deneme istemcisi ve dış sağlayıcı yoktur.
- Realm dosyasında kayıt ve parola sıfırlama kapalı başlar. Yeni kurulum e-postasız açılırsa bu iki özellik çalışmaz.
- Canlı sunucuda kayıt ve parola sıfırlama açıktır. Bu ayarı `kayit-ac.sh` yaptı.
- Kayıt formunda parola alanı yoktur. Kullanıcı önce e-postasını doğrular, sonra parolasını belirler.
- Canlı sunucuda güvenlik bildirimi e-postaları açıktır. Hatalı giriş e-postası kapalıdır.
- E-posta anahtarı yalnız `idpass.dev` adından gönderim yapabilir. Anahtar başka bir iş yapamaz.
- Parolalar yalnız sunucudaki `secret.env` dosyasında durur. Bu dosya depoya girmez.

## Cloudflare kaydı

`idpass.dev` alanını Cloudflare yönetir. Giriş adresinin kaydı şöyledir:

| Alan | Değer |
| --- | --- |
| Type | `A` |
| Name | `pass` |
| IPv4 address | `195.201.105.107` |
| Proxy status | `DNS only` |
| TTL | `Auto` |

Proxy kapalı kalmalıdır. Caddy sertifikayı 443 portundan kendisi alır. Proxy açılırsa sertifika yenilenemez.

## E-posta

Giriş sunucusu e-postayı Resend servisiyle gönderir. Resend'in Avrupa bölgesi (`eu-west-1`) seçildi. Gönderen adres `no-reply@idpass.dev` olur.

b3d e-postayı doğrudan gönderemez. Hetzner 25 portunu kapalı tutar. Keycloak bu yüzden Resend'e 587 portundan bağlanır.

Resend alan adını şu Cloudflare kayıtlarıyla doğrular:

| Type | Name | Değer | Proxy |
| --- | --- | --- | --- |
| `TXT` | `resend._domainkey` | Resend panelindeki DKIM anahtarı | Yok |
| `CNAME` | `rsend` | `rsend-euw1.forge.rmta.net` | `DNS only` |
| `CNAME` | `send` | `send.forge.rmta.net` | `DNS only` |
| `TXT` | `_dmarc` | `v=DMARC1; p=none;` | Yok |

DKIM, e-postanın gerçekten bu alandan geldiğini kanıtlayan imzadır. DMARC, alıcıya sahte e-postayla ne yapacağını söyler.

E-posta ayarını şu adımlarla kurun:

1. Resend'de yalnız gönderim yetkisi olan bir anahtar açın. Anahtarı yalnız `idpass.dev` alanıyla sınırlayın.
2. Anahtarı `secret.env` içindeki `SMTP_PASSWORD` satırına yazın. `SMTP_USER` değeri `resend` olur.
3. Ayarı realm'e yazın: `sudo /opt/idpass-pass/smtp-ayarla.sh`
4. Deneme e-postası gönderin: `sudo /opt/idpass-pass/smtp-dene.sh delivered@resend.dev`
5. Resend panelinin "Emails" sayfasında iletinin "Delivered" olduğunu görün.

`delivered@resend.dev` Resend'in deneme adresidir. Bu adrese giden ileti gerçek bir kişiye ulaşmaz.

Betikler Keycloak'ı yeniden başlatmaz. Anahtarı değiştirmek için 2. ve 3. adımı yeniden uygulayın.

E-posta çalışınca kaydı ve parola sıfırlamayı açın: `sudo /opt/idpass-pass/kayit-ac.sh`

Betik önce e-posta ayarını denetler. E-posta ayarı yoksa betik hiçbir şeyi değiştirmez.

### Güvenlik bildirimi e-postaları

Keycloak bazı değişikliklerde kullanıcıya e-posta gönderir. Bu e-postaya güvenlik bildirimi denir. Kullanıcı bu e-postayla tanımadığı bir değişikliği fark eder.

Şu değişiklikler e-posta gönderir:

| Olay | Ne zaman olur? | E-postanın konusu |
| --- | --- | --- |
| `UPDATE_CREDENTIAL` | Kullanıcı bir giriş yöntemi ekler ya da değiştirir. Örneğin parolasını değiştirir. | "Bir giriş yönteminiz değişti" |
| `REMOVE_CREDENTIAL` | Kullanıcı bir giriş yöntemini kaldırır. | "Bir giriş yönteminiz kaldırıldı" |

E-posta değişen yöntemin adını da yazar. Örneğin "Değişen yöntem: Parola" yazar. Parola, doğrulama uygulaması ve geçiş anahtarı birer giriş yöntemidir.

Doğrulama uygulaması, giriş için tek kullanımlık kod üreten telefon uygulamasıdır.

Hatalı giriş e-postası (`LOGIN_ERROR`) gönderilmez. Bu e-postayı dışarıdan biri tetikleyebilir. Kaba kuvvet koruması art arda girilen yanlış parolayı durdurur. Bu koruma hesabı 5 yanlış parolada 5 ile 15 dakika kilitler. Kilit açılınca deneme yeniden başlar. Böylece bir hesap için günde yaklaşık 1.000 e-posta gidebilir. Resend'in ücretsiz planı günde 100 e-posta gönderir. Kota biterse doğrulama e-postaları da gitmez.

Eski olay adları da gönderilmez. Bunlar `UPDATE_PASSWORD`, `UPDATE_TOTP` ve `REMOVE_TOTP` olaylarıdır. Keycloak bu olayları yeni adlarla birlikte üretir. Örneğin parola değişince hem `UPDATE_PASSWORD` hem `UPDATE_CREDENTIAL` olur. Eski adlar kalırsa kullanıcı aynı değişiklik için iki e-posta alır.

Bu kuralı `compose.yaml` içindeki `KC_SPI_EVENTS_LISTENER__EMAIL__EXCLUDE_EVENTS` ayarı koyar. Ayar Keycloak açılırken okunur.

Bu ayar 25 Aralık 2026 Cuma günü yerel bir kopyada denendi. Kopya canlı realm dosyasını ve canlı temayı kullandı. Üç değişikliğin her biri tek e-posta gönderdi:

1. Parola değişikliği
2. Doğrulama uygulaması ekleme
3. Doğrulama uygulamasını kaldırma

Bildirimleri şu adımlarla açın:

1. `compose.yaml` dosyasını sunucuya kopyalayın.
2. Yalnız Keycloak'ı yeniden açın: `docker compose --project-directory /opt/idpass-pass up -d --no-deps keycloak`
3. Bildirimleri açın: `sudo /opt/idpass-pass/bildirim-ac.sh`

Betik önce ayarı ve e-posta ayarını denetler. Biri eksikse betik hiçbir şeyi değiştirmez. Betik var olan olay dinleyicilerini korur. Olay dinleyicisi, Keycloak'ın her olayda çalıştırdığı eklentidir.

## Kurulum

Bu adımları b3d'de root kullanıcısı yapar. Kurulum bir kez yapılır.

1. Klasörü açın: `mkdir -p /opt/idpass-pass/realm && chmod 700 /opt/idpass-pass`
2. `compose.yaml` dosyasını `/opt/idpass-pass/` klasörüne kopyalayın.
3. Realm dosyasını `/opt/idpass-pass/realm/` klasörüne kopyalayın.
4. `secret.env.example` dosyasını `/opt/idpass-pass/secret.env` adıyla kopyalayın.
5. `secret.env` içindeki iki parolayı `openssl rand -hex 24` çıktısıyla değiştirin.
6. Sır dosyasını kilitleyin: `chmod 600 /opt/idpass-pass/secret.env`
7. Compose'un sır dosyasını okuması için bağlantı açın: `ln -s secret.env /opt/idpass-pass/.env`
8. idpass kaynağını alın: `git clone https://github.com/atonota/idpass.git /opt/idpass-pass/src`
9. Kaynağı canlı sürüme getirin: `git -C /opt/idpass-pass/src checkout 10eef6d`
10. E-posta temasını #312 birleşmesinden alın: `git -C /opt/idpass-pass/src checkout 1deb362f -- theme/email`
11. Dil seçimi düzeltmesini #383'ten alın: `git -C /opt/idpass-pass/src checkout aab6575 -- theme/login/template.ftl theme/login/resources/css/identity.css`
12. İmajı derleyin: `docker build -t idpass-pass:10eef6d-eposta-dil /opt/idpass-pass/src`
13. Sunucuyu başlatın: `docker compose --project-directory /opt/idpass-pass up -d`
14. Caddy dosyasını `/etc/caddy/sites/` klasörüne kopyalayın.
15. Caddy'nin günlük dosyasını açın: `install -o caddy -g caddy -m 640 /dev/null /var/log/caddy/pass.idpass.dev.log`
16. Caddy'yi yeniden yükleyin: `systemctl reload caddy`
17. Yönetim ekranını Tailscale'e açın: `tailscale serve --bg --https=8446 http://127.0.0.1:18180`

15. adım atlanırsa Caddy yeni ayarı reddeder. O zaman eski ayarla çalışmayı sürdürür.

## Doğrulama

Kurulumdan sonra şu komutları çalıştırın.

```sh
issuer='https://pass.idpass.dev/realms/platform'
curl -fsS "${issuer}/.well-known/openid-configuration" | jq -e --arg issuer "$issuer" '.issuer == $issuer'
curl -s -o /dev/null -w '%{http_code}\n' https://pass.idpass.dev/admin/
```

İlk komut `true` yazmalıdır. İkinci komut `404` yazmalıdır.

Depodaki dosyaları şu testle denetleyin:

```sh
python3 -I -B -m unittest discover -s sunucu/idpass-pass/tests
```

## Realm dosyasını yeniden üretme

idpass deposundaki `keycloak.json` değişebilir. Bu durumda realm dosyasını yeniden üretin:

```sh
sh sunucu/idpass-pass/realm-uret.sh <idpass-deposu>/keycloak.json > sunucu/idpass-pass/realm/platform-realm.json
```

Keycloak realm dosyasını yalnız ilk açılışta okur. Realm zaten varsa dosyadaki değişiklik canlıya geçmez. Canlı realm'daki değişikliği yönetim ekranından yapın.

## Geri dönüş

Giriş sunucusunu kapatmak gerekirse bu adımları sırayla uygulayın.

1. Cloudflare'de `pass` kaydını silin. Başka kayda dokunmayın.
2. b3d'de Caddy dosyasını silin: `rm /etc/caddy/sites/pass.idpass.dev.caddy`
3. Caddy'yi yeniden yükleyin: `systemctl reload caddy`
4. Yönetim adresini kapatın: `tailscale serve --https=8446 off`
5. Sunucuyu durdurun: `docker compose --project-directory /opt/idpass-pass down`

5. adım veritabanını silmez. Veriler `idpass-pass_db` biriminde kalır. Birimi yalnız proje sahibinin açık kararıyla silin.

## Sürüm kaydı

| Tarih | İmaj | İçerik |
| --- | --- | --- |
| 24 Aralık 2026 Perşembe | `idpass-pass:10eef6d` | İlk canlı sürüm. |
| 24 Aralık 2026 Perşembe | `idpass-pass:10eef6d-eposta` | Aynı sürüm ve idpass #312'nin e-posta teması. |
| 25 Aralık 2026 Cuma | `idpass-pass:10eef6d-eposta-dil` | Aynı sürüm, e-posta teması ve idpass #383'ün dil seçimi düzeltmesi. Dil seçimi giriş kartının en üstündedir. |

`10eef6d-eposta` imajı idpass ana dalının tamamını almaz. Ana dalda yönetim ekranı için yeni bir ağ süzgeci var. Süzgeç `IDPASS_ADMIN_NETWORKS` ayarını ister. Ayar yoksa yönetim ekranı yalnız sunucunun kendi adresine açılır. Bu yüzden Tailscale yönetim yolu kapanabilir. Ana dala geçmeden önce bu ayarı Tailscale ağına göre yazın.

Yeni bir sürüme geçiş bozulursa eski imaja dönün:

1. `secret.env` içindeki `IDPASS_REV` değerini eski sürüme çevirin.
2. Yalnız Keycloak'ı yeniden açın: `docker compose --project-directory /opt/idpass-pass up -d --no-deps keycloak`

Örneğin dil düzeltmesinden dönmek için `IDPASS_REV` değerini `10eef6d-eposta` yapın.

## Açık işler

- Gerçek bir kullanıcıyla giriş henüz denenmedi. Canlı sayfaya parolayı yalnız kullanıcının kendisi yazar.
- Güvenlik bildirimi canlı sunucuda gerçek bir hesapla denenmedi. Yerel kopyada denendi.
- Geçiş anahtarı ekleme yerel kopyada denenmedi. Bu deneme gerçek bir cihaz ister.
- Bu klasörün testi metaops CI'ına eklenmedi. CI dosyası SecOps onayı ister.
