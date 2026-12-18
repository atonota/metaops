# Plane kurulumu

Plane, Agentix'in görev kaynağıdır. Ajanlar görevi Plane'den alır ve yorumu Plane'e yazar.

Plane ajan sunucusuna kurulmaz. Plane kendi sunucusuna kurulur. Bu karar `sunucu/KARAR.md` dosyasındadır.

## Bu klasörde ne var?

| Dosya | İçerik |
| --- | --- |
| `kur_plane.py` | Kurulum aracı. Yalnız standart kitaplığı kullanır |
| `surum.json` | Plane'in sürümü, iki resmî dosyanın özeti ve 13 imajın özeti |

Özet, bir dosyanın parmak izidir. Dosya değişirse özet de değişir.

Plane'in kodu ve kurulum dosyaları bu depoya kopyalanmaz. Plane'in lisansı AGPL-3.0'dır. Bu deponun lisansı MIT'tir. Araç iki resmî dosyayı kurulum sırasında indirir.

## Araç ne yapar?

1. Araç verilen adresi denetler. Adres internete açıksa araç durur.
2. Araç iki resmî dosyayı indirir. Dosyanın özeti `surum.json` ile uyuşmazsa araç durur.
3. Araç ayar dosyasını yazar. Parolalar rastgele üretilir.
4. Araç imajları indirir. İmajlar inmezse çalışan Plane'e dokunulmaz.
5. Araç Plane'i açar ve Plane yanıt verene kadar bekler.
6. Araç kurulan sürümü `.kurulu-surum` dosyasına yazar.

Araç Plane'i hiç durdurmaz ve hiç silmez. Araç veriyi de silmez.

## Sunucu ne ister?

Bu ölçüm 18 Aralık 2026 Cuma günü yapıldı. Ölçüm Mac üstündeki Linux sanal makinesinde ve boş kurulumda yapıldı.

| Ölçü | Değer |
| --- | --- |
| Boşta bellek kullanımı | Yaklaşık 1,3 GB |
| Plane belgesindeki en az bellek | 4 GB |
| Plane belgesinin canlı kullanım önerisi | 8 GB |
| Servis sayısı | 13 |
| İlk açılış süresi | Yaklaşık 70 saniye |

Plane'in kullanım altındaki belleği ölçülmedi.

## Kurulum

Ajanlar sunucuya dağıtım yapmaz (CD-5). Kurulumu DevOps sorumlusu yapar.

1. Sunucuya Docker Engine ve Docker Compose kurun.
2. Sunucuyu özel ağa bağlayın. Sunucunun özel ağ adresini not edin.
3. Depoyu sunucuda bir klasöre alın. İstenen commit'e geçin.
4. Aracı sunucunun özel ağ adresiyle çalıştırın:

   ```bash
   python3 -I sunucu/plane/kur_plane.py --bind <özel ağ adresi>
   ```

5. Çıkış kodunu okuyun:

   | Kod | Anlamı | Yapılacak iş |
   | --- | --- | --- |
   | 0 | Plane çalışıyor ve yanıt veriyor | 6. adıma geçin |
   | 2 | Kurulum bitmedi | Aracın son satırını ve kapsayıcı günlüklerini okuyun |

6. Plane'i sorun. Yanıt kodu 200 olmalıdır:

   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' http://<özel ağ adresi>:8791/api/instances/
   ```

7. Tarayıcıda `http://<özel ağ adresi>:8791/god-mode/` adresini açın. İlk yönetici hesabını proje sahibi kurar.

Araç dosyalarını `/opt/plane` klasörüne yazar. Klasörü `--workdir` ile değiştirebilirsiniz. Portu `--port` ile değiştirebilirsiniz.

## Ayar dosyası

- Ayar dosyasının adı `plane.secret.env` olur. Dosya `/opt/plane` klasöründe durur.
- Dosyayı yalnız sahibi okur. Dosya depoya girmez.
- Araç ikinci kez çalışınca parolaları değiştirmez. Araç sizin değiştirdiğiniz ayarı da korur.
- Araç üç ayarı her seferinde yeniden yazar: sürüm, port ve adres.
- Bu dosyayı kaybederseniz Plane veritabanına bağlanamaz. Dosyayı yedekleyin.

## Sürüm yükseltme

1. Plane'in veritabanını yedekleyin. Plane yükselirken veritabanını değiştirir.
2. `surum.json` dosyasını bir PR ile yeni sürüme çekin. Yeni özetleri de yazın.
3. PR birleşince aracı yeniden çalıştırın.

Araç eski sürüme kendiliğinden dönmez. Veritabanı değiştiği için geri dönüş yedekten yapılır.

## Denetimler

1. Hızlı testler Docker istemez. Komutu deponun kökünde çalıştırın:

   ```bash
   python3 -I -B -m unittest discover -s sunucu/tests
   ```

2. Gerçek kurulum denemesi elle yapılır. Deneme için ayrı klasör ve ayrı proje adı verin:

   ```bash
   python3 -I sunucu/plane/kur_plane.py --bind 127.0.0.1 --port 18180 --workdir /tmp/plane-prova --project mo-plane-prova
   ```

   Denemeden sonra `mo-plane-prova` projesini siz kapatın. Araç kapatmaz.

## Sınırlar

- Plane yalnız verilen özel adreste dinler. Araç `0.0.0.0` adresini ve internet adresini reddeder.
- Yalnız HTTP portu açılır. Şifrelemeyi özel ağ sağlar.
- Araç zamanlanmış iş kurmaz. Yedek almayı da araç yapmaz.
