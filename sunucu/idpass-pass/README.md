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

Realm, giriş ayarlarının durduğu bölümdür. Canlı realm'ın adı `platform` olur.

## Güvenlik sınırları

- Keycloak yalnız `127.0.0.1:18180` adresini dinler. Dışarıdan doğrudan erişilemez.
- Herkese açık trafik b3d'deki Caddy üzerinden gelir.
- Caddy şu yolları dışarıya 404 ile kapatır: `/admin`, `/realms/master`, `/metrics` ve `/health`.
- Yönetim ekranı Tailscale üzerinden açılır. Bu ayarı `tailscale serve` komutu yapar.
- Realm dosyasında deneme kullanıcısı, deneme istemcisi ve dış sağlayıcı yoktur.
- Kayıt ve parola sıfırlama kapalıdır. Canlı e-posta ayarı gelince bu iki özellik açılır.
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
9. Kaynağı `secret.env` içindeki sürüme getirin: `git -C /opt/idpass-pass/src checkout 10eef6d`
10. İmajı derleyin: `docker build -t idpass-pass:10eef6d /opt/idpass-pass/src`
11. Sunucuyu başlatın: `docker compose --project-directory /opt/idpass-pass up -d`
12. Caddy dosyasını `/etc/caddy/sites/` klasörüne kopyalayın.
13. Caddy'nin günlük dosyasını açın: `install -o caddy -g caddy -m 640 /dev/null /var/log/caddy/pass.idpass.dev.log`
14. Caddy'yi yeniden yükleyin: `systemctl reload caddy`
15. Yönetim ekranını Tailscale'e açın: `tailscale serve --bg --https=8446 http://127.0.0.1:18180`

13. adım atlanırsa Caddy yeni ayarı reddeder. O zaman eski ayarla çalışmayı sürdürür.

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

Yeni bir sürüme geçiş bozulursa eski imaja dönün:

1. `secret.env` içindeki `IDPASS_REV` değerini eski sürüme çevirin.
2. Sunucuyu yeniden başlatın: `docker compose --project-directory /opt/idpass-pass up -d`

## Açık işler

- Canlı e-posta ayarı yapılmadı. Bu yüzden kayıt ve parola sıfırlama kapalıdır.
- Gerçek bir kullanıcıyla giriş henüz denenmedi.
- Bu klasörün testi metaops CI'ına eklenmedi. CI dosyası SecOps onayı ister.
