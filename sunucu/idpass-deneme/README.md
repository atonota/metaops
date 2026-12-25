# idpass deneme ortamı

Bu klasör idpass giriş sunucusunun deneme ortamını kurar. Ortam canlıdan ayrıdır. Ortam b3d sunucusunda `/opt/idpass-deneme` klasöründe çalışır.

Bu ortam iki görevin işidir:

- IP-B58: Canlıyla aynı sürümü kullanan yalıtılmış deneme ortamı.
- IP-B37: Giriş arızası uyarısının nöbetçiye ulaşması.

## Ortamda neler var?

| Parça | Görevi | Adres |
| --- | --- | --- |
| Keycloak | Giriş sunucusu. Canlıyla aynı imajı kullanır. | https://b3d.tail943ef4.ts.net:8447 |
| PostgreSQL | Deneme veritabanı. Birimin adı `idpass-deneme_db`. | yalnız iç ağ |
| Mailpit | Deneme posta kutusu. Bütün e-postalar buraya düşer. | https://b3d.tail943ef4.ts.net:8448 |
| Prometheus | Giriş ölçümlerini okur ve uyarı kurallarını işler. | `127.0.0.1:19090` |
| Alertmanager | Uyarıyı nöbetçi adresine gönderir. | `127.0.0.1:19093` |

İki adres yalnız Tailscale ağında açılır. Herkese açık DNS kaydı yoktur.

## Yalıtım

- Ortam canlı veritabanını kullanmaz. Kendi birimi ve kendi ağı vardır.
- Ortam canlı sır dosyasını okumaz. `kur.sh` yeni değerler üretir.
- Ortama gerçek kişi verisi girmez. Tek hesap uydurma bir deneme hesabıdır.
- E-postalar gerçek kişilere gitmez. Hepsi Mailpit'e düşer.

## Kurulum

Bu adımları b3d'de root kullanıcısı yapar.

1. Klasörü açın: `mkdir -p /opt/idpass-deneme/realm /opt/idpass-deneme/izleme && chmod 700 /opt/idpass-deneme`
2. Bu klasördeki `compose.yaml`, `kur.sh` ve `secret.env.example` dosyalarını `/opt/idpass-deneme/` klasörüne kopyalayın.
3. `izleme/` klasöründeki üç dosyayı `/opt/idpass-deneme/izleme/` klasörüne kopyalayın.
4. Canlı realm dosyasını kopyalayın: `sunucu/idpass-pass/realm/platform-realm.json`
5. Kurulumu başlatın: `/opt/idpass-deneme/kur.sh`

Betik sır dosyası yoksa yeni değerlerle bir sır dosyası üretir. Sonra servisleri açar. Ardından realm'e Mailpit ayarını ve deneme hesabını yazar. En son Tailscale adreslerini açar ve sürüm kaydını yazar.

Betiği yeniden çalıştırmak güvenlidir. Var olan sır dosyası ve veritabanı korunur.

## Sürüm

Deneme ortamı canlıyla aynı imajı kullanır. Sürüm `secret.env` içindeki `IDPASS_REV` değeridir. Canlı sürüm değişince bu değeri de değiştirin. Sonra `kur.sh` betiğini yeniden çalıştırın. Sürüm kaydı `/opt/idpass-deneme/surum-kaydi.txt` dosyasındadır. Kayıtta sır yoktur.

## Giriş arızası uyarısı

Keycloak giriş olaylarından ölçüm üretir. Ölçümde kullanıcı adı, e-posta ve IP adresi yoktur.

Uyarı kuralları `izleme/kurallar.yml` dosyasındadır:

1. **Hata oranı:** Son 10 dakikada en az 20 giriş denemesi vardır. Bunların yarısından çoğu hatalıdır.
2. **Erişim:** Giriş sunucusu 2 dakika yanıt vermez.

Eşikler öneridir. Kesin değeri ürün sahibi IP-S01 kararında onaylar.

Uyarı deneme ortamında `nobetci@deneme.test` adresine gider. Adres Mailpit'tedir. Gerçek nöbetçi kanalını DevOps sorumlusu seçer. Kanal `izleme/alertmanager.yml` dosyasında değişir.

Bilinen sınır şudur: Bir hata türü ilk kez görülünce Prometheus o sayacı sıfırdan başlatır. Bu yüzden o ilk hata dalgası uyarı eşiğine sayılmaz. Sonraki dalgalar sayılır.

## Doğrulama

25 Aralık 2026 Cuma günü yapılan denemenin sonuçları şunlardır. Saatler UTC'dir.

| Deneme | Sonuç |
| --- | --- |
| Keşif belgesindeki yayıncı adresi | `https://b3d.tail943ef4.ts.net:8447/realms/platform` |
| Deneme hesabıyla giriş | Belirteç alındı. |
| Canlı ve deneme sır dosyaları | Özetler farklı. |
| Deneme veritabanı ve ağı | `idpass-deneme_db` birimi ve `idpass-deneme_default` ağı. Canlı birim bağlı değil. |
| Canlı servis | Deneme boyunca keşif belgesi 200 yanıtı verdi. |
| 25 yanlış parola | Hata oranı uyarısı 10:20:59'da başladı. E-posta 10:21:09'da nöbetçi adresine ulaştı. |
| Uyarı metni | Servis, sürüm ve realm var. Kullanıcı adı, e-posta, parola ve IP adresi yok. |
| Giriş sunucusu durduruldu | Erişim uyarısı 10:25:21'de başladı. E-posta 10:25:24'te ulaştı. |
| Giriş sunucusu açıldı | Kapanış e-postası 10:26:24'te ulaştı. |
| Hata dalgası bitti | 10 dakikalık pencere doldu. Kapanış e-postası 10:31:09'da ulaştı. |

## Sürüm adayı denemesi (IP-B58)

`aday.mjs` betiği bir sürüm adayını yalıtılmış bir Docker ağına kurar. Frappe 16, idpass_cloud ve Keycloak imajı aynı commit'ten gelir. Deneme müşterisi kayıt olur, e-postasını onaylar ve Frappe paneline oturumla döner. Deneme bitince kapsayıcılar silinir.

Adımlar şunlardır:

1. Sürüm kaynağını alın: `git clone --branch v0.1.0 --depth 1 https://github.com/atonota/idpass.git /opt/idpass-deneme/aday/idpass`
2. Keycloak imajını derleyin: `docker build -t idpass-aday:v0.1.0 /opt/idpass-deneme/aday/idpass`
3. Gereken imajları indirin: `frappe/erpnext:v16.55.0`, `mariadb:11.8`, `redis:7.4-alpine`, `axllent/mailpit:v1.34.0`.
4. Python paketlerini `install-trial.mjs` içindeki `downloadWheels` ile indirin. b3d'de pip yoktur. Paketleri başka makinede indirip `/opt/idpass-deneme/aday/wheels/` klasörüne kopyalayın.
5. Denemeyi başlatın: `cd /opt/idpass-deneme/aday && node aday.mjs`

25 Aralık 2026 Cuma günü v0.1.0 denendi. Yedi adımın yedisi geçti. Keycloak 26.8.2, Frappe 16.56.0 ve idpass_cloud 0.1.0 birlikte çalıştı. Keycloak imajının kimliği `sha256:62d3c7be407fe994eb46aca3a5e7d7173977440c4b4d2dcc9c21b30bd8a1811f` oldu.

Müşteri örneği de aynı gün b3d'de denendi. Paket sürüm sayfasından indirildi. `sha256sum -c SHA256SUMS` sonucu "OK" oldu. Paket boş bir klasöre kuruldu ve yüklendi.

## Yük ölçümü (IP-S01)

`yuk-olcumu.mjs` betiği deneme ortamında giriş yükü üretir. Her işçi önce giriş sayfasını açar, sonra parolayla belirteç alır. Betik yanıt sürelerini ve hata oranını yazar.

Betiği b3d'de şöyle çalıştırın:

```bash
cd /opt/idpass-deneme && set -a && . ./secret.env && set +a
HESAP_SAYISI=50 SURE_SN=600 ISCI=50 HEDEF_HIZ=10 node yuk-olcumu.mjs
```

Ölçümü 50 ayrı deneme hesabıyla yapın. Tek hesabın girişleri sıraya girer ve ölçüm yanlış çıkar. Hesapları açma adımı IP-S01 karar belgesindedir. Sonuçlar da o belgededir.

## Olay müdahalesi provası (IP-B63)

`olay-provasi.sh` betiği iki senaryoyu canlandırır:

- `A`: Doğrulama e-postaları gitmiyor.
- `B`: Şüpheli bir yönetici hesabı kullanıcı listesini okuyor.

Betiği b3d'de şöyle çalıştırın: `/opt/idpass-deneme/olay-provasi.sh A`. Betik her adımı saatiyle `olay-kaydi-A.txt` dosyasına yazar. Roller arasındaki iletiler Mailpit'e gider. Sonuçlar IP-B63 karar belgesindedir.

## Kaldırma

Deneme ortamını kaldırmak için şu komutu kullanın:

```bash
docker compose --project-directory /opt/idpass-deneme down -v
```

Bu komut yalnız deneme ortamını ve onun birimlerini siler. Canlı ortam etkilenmez. `-v` seçeneğini canlı klasörde asla kullanmayın.

Tailscale adreslerini de kapatın:

```bash
tailscale serve --https=8447 off
tailscale serve --https=8448 off
```

## Açık işler

- Gerçek nöbetçi kanalı seçilmedi.

Testleri şu komut çalıştırır:

```bash
python3 -I -B -m unittest discover -s sunucu/idpass-deneme/tests
```
