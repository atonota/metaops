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

## Bir görev nasıl yürür

1. İşçi görevi sıradaki boş hesaba verir.
2. Ajan görevin hâlâ gerekli olduğunu denetler.
3. Görev gereksizse ajan hiçbir şey değiştirmez.
4. Görev gerekliyse ajan önce düşen testi yazar. Sonra kodu yazar.
5. Ajan kendi dalını gönderir ve `main` dalına PR açar.
6. PR'ı ProPR inceler ve birleştirir. Kuyruk ve ajan PR birleştirmez.

Her hesap aynı anda tek görev yürütür. Kod 01 hesabını reddeder. Şu hesaplar kullanılabilir:

- Claude 02, 03, 04 ve 05 hesapları.
- `agy-opus` Antigravity'de Claude Opus modelini kullanır.
- `agy-gemini` Antigravity'de Gemini 4 Carbon modelini kullanır.

İki Antigravity yuvası turksab.yonetim Google hesabını kullanır. Bu hesabın girişi ayrı bir ev klasöründedir. Varsayılan Google hesabı yasaktır ve kullanılmaz. Her modelin kotası ayrıdır.

Antigravity ajanı git, gh ve Docker ayarlarını gerçek ev klasöründen alır. İşçi gh belirtecini ajana yalnız ortam değişkeniyle verir. Belirteç komut satırına yazılmaz.

Ajanın son satırı sonucu söyler:

- `TQ_SONUC: PR <adres>` satırı açılan PR'ı gösterir.
- `TQ_SONUC: GEREKSIZ <neden>` satırı görevin gereksiz olduğunu gösterir.
- `TQ_SONUC: KAPSAM_DISI <neden>` satırı görevin başka bir depoyu istediğini gösterir.
- `PROPR_BLOCKED: <engel>` satırı görevin bir engel yüzünden bitmediğini gösterir.

Bu satır yoksa görev "hata" sayılır.

## Depo sınırı

Kuyruk yalnız `atonota/corecore` deposunda çalışır. Bu, proje sahibinin 22 Aralık 2026 Salı günkü kararıdır. Görev başka bir depoyu istiyorsa ajan hiçbir şey değiştirmez. Ajan son satıra `TQ_SONUC: KAPSAM_DISI <neden>` yazar.

## CI denetimleri

CI, PR açılınca GitHub'da çalışan otomatik denetimlerdir.

1. Ajan PR'ı açınca denetimlerin bitmesini bekler.
2. Bir denetim düşerse ajan nedenini okur ve aynı PR'da düzeltir.
3. Ajan en çok 3 tur düzeltir.
4. `onay-kapisi` denetimi SecOps onayı bekler. Ajan bu denetimi düzeltmez.
5. Denetim 3 turdan sonra hâlâ düşüyorsa görev "engel" olur.

`ci-duzelt` komutu denetimi düşen açık corecore PR'larını bulur. Komut her PR için sıranın başına bir düzeltme görevi ekler. Bir PR için en çok bir düzeltme görevi eklenir.

`engel-kaldir` komutu engelde ya da hatada kalan görevleri yeniden sıraya koyar. Görev aynı kimlikle sıranın başına girer. Bu yüzden toplam görev sayısı artmaz. Görevin yeni sonucu eski engelin yerine geçer. Ajan istemine önceki engelin nedeni eklenir. Ajan kararı D-10 kuralına göre kendisi verir. Ajan sunucuya yine bağlanmaz.

Proje sahibi 22 Aralık 2026 Salı günü kuyruğun yalnız corecore backend görevlerinden oluşmasını istedi. Her açık görev başlığı ve açıklamasıyla sınıflandırıldı. Sınıf dosyası her görev için iki bilgi tutar. Birincisi görevin backend olup olmadığıdır. İkincisi görevin MVP içinde mi, sonra mı yapılacağıdır. `liste-guncelle` komutu backend olmayan bekleyen görevi sıradan çıkarır. Çıkan görev toplama girmez.

ProPR yalnız `propr` etiketi taşıyan PR'ı birleştirir. Bu yüzden işçi, ajanın açtığı her corecore PR'ına bu etiketi koyar. Etiket konamazsa sonuçta `etiket` alanı `false` olur. Bu durumda etiketi elle ekleyin.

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

Her komut `TQ_TEMPORAL` değişkenini ister. Değer `<b3d Tailscale adresi>:7233` olur.

1. İşçiyi başlatın:

   ```bash
   venv/bin/python -I sunucu/temporal/isci/isci_calistir.py
   ```

2. Paperclip dökümünden görev listesini yazın:

   ```bash
   venv/bin/python -I sunucu/temporal/isci/komut.py hazirla dokum.json <proje kimliği> gorevler.json
   ```

3. Kuyruğu başlatın:

   ```bash
   venv/bin/python -I sunucu/temporal/isci/komut.py baslat gorevler.json
   ```

4. Durumu okuyun:

   ```bash
   venv/bin/python -I sunucu/temporal/isci/komut.py durum
   ```

Öteki komutlar şunlardır:

- `duraklat` yeni görev vermeyi durdurur. Çalışan görev biter.
- `devam` kuyruğu sürdürür. Kapanan hesapları da yeniden açar.
- `durdur` yeni görev vermez. Çalışan görev bitince kuyruk kapanır.
- `bitir` kuyruğu hemen sonlandırır.
- `hesap-ekle <hesap>` çalışan kuyruğa hesap ekler. Örneğin `hesap-ekle agy-gemini` yazın.
- `hesap-cikar <hesap>` hesabı kuyruktan çıkarır. Hesabın çalışan görevi biter.
- `ci-duzelt --basliklar basliklar.json` denetimi düşen PR'lar için düzeltme görevi ekler.
- `engel-kaldir [görev kimlikleri]` engelde ve hatada kalan görevleri yeniden sıraya koyar. Kimlik verilmezse hepsini koyar.
- `liste-guncelle <döküm> <sınıflar> --proje <kimlik> [--uygula]` kuyrukta yalnız corecore backend görevlerini bırakır. Eksik backend görevlerini sıranın sonuna ekler. `--uygula` verilmezse komut yalnız farkı yazar.

Her şeyi kapatmak için `b3d` üzerinde `docker compose -p mo-temporal down` çalıştırın. Veri birimi silinmez.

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
