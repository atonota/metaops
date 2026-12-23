# Agentix görev kuyruğu

Bu klasör Agentix'in görev kuyruğunu tutar. Kuyruk, görevleri sırayla ajanlara verir. Kuyruğun motoru Temporal'dır. Temporal, uzun süren işleri kaldığı yerden sürdüren bir iş akışı sunucusudur.

## Parçalar

- `compose.yaml` Temporal sunucusunu tek kapsayıcıda çalıştırır. Kapsayıcı, tek bir programı yalıtılmış çalıştıran kutudur.
- `isci/` klasöründe işçi vardır. İşçi, kuyruktaki görevi alıp ajanı başlatan programdır.
- `pano/` klasöründe Türkçe ilerleme sayfası vardır.
- `tests/` klasöründe testler vardır.

Temporal sunucusu `b3d` sunucusunda çalışır. Veri bir SQLite dosyasındadır. Portlar yalnız Tailscale adresine açılır.

İşçi Mac'te çalışır. Bunun iki nedeni var:

1. Claude hesapları Mac'tedir.
2. ProPR Mac'te çalışır.

Bu yüzden kuyruk çalışırken Mac açık kalmalıdır.

## Ürün işleri

`agentix-urun-v1` iş akışı `agentix-urun-isleri-v2` kuyruğunu kullanır. Eski akışı devralmaz. Frappesetup'tan alınmış sürüm 1.0.0 uygulama formları kabul edilir. Özetler, eski görev dökümleri ve hedefi uyuşmayan formlar reddedilir. CC işleri atonota/corecore, ID işleri atonota/idpass deposuna gider. Aşamalar iş sırasını belirler. Bir ürün ötekini beklemez.

İşçi her işte kod ve test ister. PR (Pull Request — değişiklik birleştirme isteği) adresini, deposunu, dalını ve değişen dosyaları denetler. Dosya denetimi davranışın doğrulandığı anlamına gelmez. Test sonucu ve inceleme ayrıca gerekir. Var olan bir özellik için uygulama yolu ve iki test adı gerekir. Gönderilemeyen yerel kayıt yeni iş dağıtımını durdurur. Kaydı gönderip incelemeye açmadan dağıtımı sürdürmeyin. Kendiliğinden birleştirme yapılmaz.

## Görev sınırı

172 Corecore ve 133 idpass formu sabittir. Formun içeriği ve işçiye geçen tanım ayrı doğrulanır. Tek görev denemesi, tek ürünün bütün görevleri veya iki ürün birlikte kabul edilir. Denemeyi bitirdikten sonra aynı işi ikinci kez başlatmayın. Çalışan listeye ekleme ve listeden çıkarma yoktur. `ci-duzelt` ve `engel-kaldir` yalnızca çalışan akıştaki mevcut kimliği tekrar sıraya alır. Yeni görev veya yeni dal üretmez.

Claude ürün işçisi `--dangerously-skip-permissions` ile komut onayı beklemeden çalışır. Bu yetki tüm kullanıcı hesabı için ayarlanmaz. Yalnız güvenilen ürün kodunu ayrı bir çalışma ortamında çalıştırın. GitHub ve işletim sistemi izinleri geçerlidir. Kuyruk kilidi dış hizmetlerdeki kullanıcı yetkilerini sınırlandırmaz.

## Kuyruk ne zaman durur

- Bir hesabın kotası dolarsa ya da girişi düşerse o hesap kapanır. Görev kuyruğa geri döner.
- Bütün hesaplar kapanırsa kuyruk durur.
- Üst üste 5 görev "hata" ile biterse kuyruk durur.
- Kuyruk kendiliğinden yeniden başlamaz. Kuyruğu `devam` komutu sürdürür.

Kuyrukta cron yoktur. İleri tarihli zamanlayıcı ve periyodik akış da yoktur. Kuyruk başlatılınca çalışır. Liste bitince kuyruk kapanır.

## Kurulum

Temporal sunucusunu `b3d` üzerinde şöyle açın:

```bash
cd /opt/mo-temporal
echo "TEMPORAL_IP=$(tailscale ip -4)" > .env
docker compose up -d
```

İşçi için Python 3.11 ya da daha yenisi gerekir. Ortamı şöyle kurun:

```bash
uv venv --python 3.13 venv
VIRTUAL_ENV=$PWD/venv uv pip install -r sunucu/temporal/isci/requirements.txt
```

## Komutlar

Depo kökünde, indirilen iki dosyayı çevrimdışı doğrulayın. Bu komut ajan çalıştırmaz.

```bash
python3 -I sunucu/temporal/isci/komut.py dogrula corecore-gorevler.json idpass-gorevler.json
```

Önce tek bir ürün göreviyle teslimi doğrulayın. Çalışan sunucu, doğru TQ_TEMPORAL adresi, yetkili hesap, yazılabilir ürün deposu ve ana dal gerekir. İkinci terminalde aynı ortamı kullanın. Önceki işçiyi yeni kuyruğa bağlamayın.

```bash
venv/bin/python -I sunucu/temporal/isci/isci_calistir.py
# İkinci terminal
venv/bin/python -I sunucu/temporal/isci/komut.py baslat tek-gorev.json --hesaplar 02
venv/bin/python -I sunucu/temporal/isci/komut.py durum --ayrinti
```

`duraklat` yeni işleri bekletir. `devam` dağıtımı sürdürür. `durdur` çalışan işleri bekleyerek kapatır. `engel-kaldir` komutuna yalnız nedeni giderilmiş işlerin kimliklerini verin.

## İlerleme sayfası

`pano/` klasörü Türkçe bir ilerleme sayfası çalıştırır. Sayfa telefonda okunacak biçimde yapıldı.

- Sayfanın adresi `http://<b3d Tailscale adresi>:8234` olur. Adres yalnız Tailscale ağından açılır.
- Sayfa her açılışta kuyruğun durumunu Temporal'dan okur.
- Sayfa PR'ların birleşip birleşmediğini GitHub'dan anahtarsız okur. GitHub cevabı 5 dakika saklanır.
- Sayfa açık kaldıkça tarayıcı sayfayı her dakika yeniler. Sunucuda zamanlanmış iş yoktur.
- Sayfa yalnız okur. Sayfadan kuyruk durdurulamaz ve görev değiştirilemez.
- Sayfa grafikleri ECharts ile çizer. İkonlar Phosphor ikon setindendir.
- Sayfa Outfit yazı tipini de kendisi sunar. ECharts Apache-2.0, Phosphor MIT, Outfit OFL-1.1 lisanslıdır.
- Üç paket derleme sırasında npm'den indirilir. Derleme, paketin SHA-256 özeti tutmazsa durur.
- iPhone ana ekranına eklenen sayfada aşağı çekince sayfa yenilenir. Safari'nin kendi hareketi orada çalışmaz. Bu yüzden sayfa bu hareketi kendisi sağlar.
- Okur bir bölümü açtıysa ya da klavyeyle geziniyorsa sayfa kendini yenilemez. "Otomatik yenilemeyi durdur" düğmesi yenilemeyi kapatır.
- Sayfa başka bir siteye istek göndermez. Grafik kitaplığı ve ikonlar aynı kapsayıcıdan gelir.

Sayfa görev başlıklarını `basliklar.json` dosyasından okur. Bu dosya görev kimliğini görev başlığına eşler. Dosya depoya girmez. Dosyayı `/opt/mo-temporal/basliklar.json` yoluna koyun.

Sayfayı kurmak için `b3d` üzerinde şu komutu çalıştırın:

```bash
cd /opt/mo-temporal && docker compose up -d --build pano
```

## Testler

```bash
cd sunucu/temporal
python -I -m unittest discover -s tests
```

Testler Temporal'ın yerel deneme sunucusunu kullanır. Bu sunucu ilk koşuda indirilir.
