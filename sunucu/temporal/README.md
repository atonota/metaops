# Agentix görev kuyruğu

Bu klasör Agentix'in görev kuyruğunu tutar. Kuyruk, görevleri sırayla ajanlara verir. Kuyruğun motoru Temporal'dır. Temporal, uzun süren işleri kaldığı yerden sürdüren bir iş akışı sunucusudur.

## Parçalar

- `compose.yaml` Temporal sunucusunu tek kapsayıcıda çalıştırır. Kapsayıcı, tek bir programı yalıtılmış çalıştıran kutudur.
- `isci/` klasöründe işçi vardır. İşçi, kuyruktaki görevi alıp ajanı başlatan programdır.
- `taskx/` klasöründe TaskX vardır. TaskX, kuyruğun Türkçe ilerleme uygulamasıdır.
- `tests/` klasöründe testler vardır.

b3d'de iki ayrı Temporal sunucusu çalışır. Temporal 7233, Temporal 2 ise 7234 bağlantı noktasını kullanır.
İkisine de yalnızca Tailscale üzerinden erişilir. ProPR da b3d'de çalışır. ProPR kendi hesap oturumlarını kullanır.

Görevleri Hetzner sunucusundaki işçiler alır. Mac kapalıyken de kuyruk çalışır.
İki sunucu aynı Plane listesini okur. Aynı listeyi iki sunucuda birden başlatmayın.

### Kuyruğu açık tutma

`plane-baslat --kalici` seçeneği kuyruğu açık tutar. Plane boşalınca kuyruk kapanmaz.
Yeni görev gelince Plane sinyal servisi "yenile" sinyali gönderir.
corecore kuyruğu bu seçenek olmadan da açık kalır.
Proje sahibi 26 Aralık 2026 Cumartesi günü idpass kuyruğunun da açık kalmasını istedi.

### idpass hesapları

`plane-baslat --proje idpass` komutu önce beş hesabı seçer.
İşçi ikinci Antigravity hesabını doğrularsa `agy-gemini-2` hesabını da kullanır.
Bu hesap yalnızca idpass görevlerini alır.
İkinci profil için ilk profilin yanına `idpass-ikinci` klasörünü ekleyin.
Bu klasör ayrı bir profil klasörüne bağlanabilir.
Profillerin ortak üst klasöründe `idpass-hesaplar.txt` dosyasını oluşturun.
İlk satıra ilk hesabın e-posta adresini yazın.
İkinci satıra diğer hesabın adresini yazın.
Dosyayı sadece sizin hesabınız okuyabilsin. Dosyayı Git’e eklemeyin.
İşçi her görevden önce `agy login --status` sonucunu denetler.
Claude için `02`, `03` ve `04` kullanılır. Gemini için `agy-gemini` kullanılır.
Yalnızca idpass işçisi `codex-02.sh` ile Codex'i başlatabilir.
Codex, çalışma klasörünün dışına çıkmak için otomatik onay denetiminden geçer.
Hesapları sınırlamak için örneğin `--hesaplar 04,agy-gemini` ekleyin.
Plane'de “Todo” durumunda görev kalmazsa çalışma biter. İşçi yeni bir çalışma bekler.

## Ürün işleri

`agentix-urun-v1` iş akışı `agentix-urun-isleri-v2` kuyruğunu kullanır. Eski akışı devralmaz. Frappesetup'tan alınmış sürüm 1.0.0 uygulama formları kabul edilir. Özetler, eski görev dökümleri ve hedefi uyuşmayan formlar reddedilir. CC işleri atonota/corecore, ID işleri atonota/idpass deposuna gider. Aşamalar iş sırasını belirler. Bir ürün ötekini beklemez.

İşçi her işte kod ve test ister. PR (Pull Request, değişiklik birleştirme isteği) adresini, deposunu, dalını ve değişen dosyaları denetler. Dosya denetimi davranışın doğrulandığı anlamına gelmez. Test sonucu ve inceleme ayrıca gerekir. Var olan bir özellik için uygulama yolu ve iki test adı gerekir. Gönderilemeyen yerel kayıt yeni iş dağıtımını durdurur. Kaydı gönderip incelemeye açmadan dağıtımı sürdürmeyin. Kendiliğinden birleştirme yapılmaz.

## Görev sınırı

172 Corecore ve 133 idpass formu sabittir. Formun içeriği ve işçiye geçen tanım ayrı doğrulanır. Tek görev denemesi, tek ürünün bütün görevleri veya iki ürün birlikte kabul edilir. Denemeyi bitirdikten sonra aynı işi ikinci kez başlatmayın. Çalışan listeye ekleme ve listeden çıkarma yoktur. `ci-duzelt` ve `engel-kaldir` yalnızca çalışan akıştaki mevcut kimliği tekrar sıraya alır. Yeni görev veya yeni dal üretmez.

Claude ürün işçisi `--dangerously-skip-permissions` ile komut onayı beklemeden çalışır. Bu yetki tüm kullanıcı hesabı için ayarlanmaz. Yalnız güvenilen ürün kodunu ayrı bir çalışma ortamında çalıştırın. GitHub ve işletim sistemi izinleri geçerlidir. Kuyruk kilidi dış hizmetlerdeki kullanıcı yetkilerini sınırlandırmaz.

## Kuyruk ne zaman durur

- Bir hesabın kotası dolarsa ya da girişi düşerse o hesap kapanır. Görev kuyruğa geri döner.
- Bütün hesaplar kapanırsa kuyruk durur.
- Üst üste 5 görev "hata" ile biterse kuyruk durur.
- Kuyruk kendiliğinden yeniden başlamaz. Kuyruğu `devam` komutu sürdürür.

Kuyrukta cron yoktur. İleri tarihli zamanlayıcı ve periyodik akış da yoktur. Kuyruk başlatılınca çalışır. corecore kuyruğu liste bitince kapanmaz. Yeni görevi bekler.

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

## Plane kuyruğu

Proje sahibi 23 Aralık 2026 Çarşamba günü görev kaynağını değiştirdi. Görevler artık Plane'den gelir. Plane, görev takip uygulamasıdır.

Plane'de üç proje vardır: `idpass`, `corecore` ve `corecore-web`. Her proje kendi kuyruğuyla çalışır.

| Proje | Temporal | İş akışı ve kuyruk | Depo |
| --- | --- | --- | --- |
| `idpass` | `mo-temporal`, port 7233 | `agentix-plane-idpass` | `atonota/idpass` |
| `corecore` | `mo-temporal`, port 7233, tek sayılı görevler | `agentix-plane-corecore` | `atonota/corecore` |
| `corecore` | `mo-temporal2`, port 7234, çift sayılı görevler | `agentix-plane-corecore` | `atonota/corecore` |
| `corecore-web` | `mo-temporal`, port 7233 | `agentix-plane-corecore-web` | `atonota/corecore-web` |

Proje sahibi bu eşlemeyi 26 Aralık 2026 Cumartesi günü yeniden değiştirdi. Temporal 1 idpass'i geliştirir. corecore'u iki sunucu birlikte geliştirir.

- Temporal 1'in corecore işçisi tek sayılı görevleri alır. Bu işçide `TQ_PLANE_PAY=1/2` ayarı vardır.
- Temporal 2'nin corecore işçisi çift sayılı görevleri alır. Bu işçide `TQ_PLANE_PAY=0/2` ayarı vardır.
- Böylece iki sunucu aynı görevi almaz.
- Bir işçinin payını değiştirmeden önce o kuyruğu `duraklat` komutuyla duraklatın. Çalışan görevler bitince işçiyi yeniden başlatın. Sonra `devam` komutunu gönderin.

### İşçi bir görevi nasıl alır

1. Bir hesap boşalınca iş akışı Plane'e sorar.
2. Plane'de "Todo" durumundaki en acil ve en eski iş seçilir.
3. İşçi işi "In Progress" durumuna alır ve yorum yazar.
4. Ajan kodu, testi ve PR'ı hazırlar.
5. İşçi sonucu Plane'e yorum olarak yazar. PR adresi bağlantı olarak eklenir.
6. Hesap boşalınca 1. adım yeniden başlar.

Sonuca göre iş şu duruma geçer:

| Sonuç | Plane durumu |
| --- | --- |
| PR ya da "gereksiz" | "Done" |
| Engel, hata ya da yerel kayıt | "Engelli" |
| Kota ya da giriş sorunu | "Todo", başka hesap alır |

Kuyruk Plane'i belli aralıkla yoklamaz. Kuyruk Plane'e iki olayda yeniden bakar:

1. Bir ajan işini bitirir.
2. Biri `yenile` komutunu çalıştırır.

Plane'de iş kalmazsa corecore kuyruğu açık kalır ve bekler. Bu olaylardan biri olunca yeni görevi alır. Kuyruğu `durdur` komutu kapatır. idpass kuyruğu liste bitince kapanır.

Corecore PR'larına işçi `propr` etiketi koyar. ProPR yalnız bu etiketi taşıyan PR'ı birleştirir. idpass'te CI ve ProPR yoktur. Bu yüzden idpass PR'ına etiket konmaz.

### Hangi iş alınır

- İçe aktarılan 305 görev kendi kimliğini taşır. Örneğin `ID-01` ya da `CC-49`.
- Proje sahibi Plane'de yeni iş açabilir. Bu iş `ID-P140` gibi bir kimlik alır.
- Ajan da işçinin anahtarıyla yeni iş açabilir. İşçi bu işi de alır. Bu, proje sahibinin 26 Aralık 2026 Cumartesi günkü kararıdır.
- Başka ürünün kimliğini taşıyan iş de alınmaz.

### Kurulum

Plane kurulumu `sunucu/plane/README.md` dosyasındadır. Kurulumdan sonra Plane'in içinde `sunucu/plane/hazirla.py` betiğini çalıştırın. Betik işçi hesabını, çalışma alanını ve anahtarı açar.

Anahtarı Mac'te yalnız sahibinin okuyabildiği bir dosyada tutun. Örnek yol `~/.config/agentix/plane.anahtar` olur. Anahtar depoya ve ekrana yazılmaz.

Görevleri bir kez içe aktarın:

```bash
TQ_PLANE_URL=http://<b3d>:8791 TQ_PLANE_ANAHTAR=~/.config/agentix/plane.anahtar \
  venv/bin/python -I sunucu/temporal/isci/plane_aktar.py gorevler.json --sonuclar eski-durum.json
```

Aktarma aracını yalnız bir kez çalıştırın. Plane'in API'si arşivdeki işleri listelemez. Araç yeniden çalışırsa arşivdeki görevleri ikinci kez açar.

Yalnız depoya girmiş işi arşivleyin. Örneğin PR'ı birleşmiş ya da kodu ve testi ana dalda olan iş arşive girer. PR'ı hâlâ açık olan iş "Done" durumunda kalır ama arşive girmez.

İkinci Temporal sunucusunu b3d üzerinde şöyle açın:

```bash
mkdir -p /opt/mo-temporal2 && cp compose.yaml /opt/mo-temporal2/ && cd /opt/mo-temporal2
printf "TEMPORAL_IP=$(tailscale ip -4)\nTEMPORAL_PORT=7234\nTEMPORAL_UI_PORT=8235\nTASKX_PORT=8236\n" > .env
docker compose -p mo-temporal2 up -d temporal
```

### Başlatma

Her proje için bir işçi açın. İşçi `TQ_PLANE_PROJE` değişkenindeki projeden başka iş almaz.

```bash
TQ_TEMPORAL=<b3d>:7233 TQ_PLANE_PROJE=corecore TQ_PLANE_URL=http://<b3d>:8791 \
  TQ_PLANE_ANAHTAR=~/.config/agentix/plane.anahtar venv/bin/python -I sunucu/temporal/isci/isci_calistir.py
```

Sonra kuyruğu başlatın:

```bash
TQ_TEMPORAL=<b3d>:7233 venv/bin/python -I sunucu/temporal/isci/komut.py plane-baslat --proje corecore --hesaplar 02,03,agy-opus
```

idpass için aynı komutları `7234` portu, `idpass` adı ve `04,agy-gemini` hesaplarıyla çalıştırın.

### Durdurma

Öteki komutlar kuyruğu `TQ_KUYRUK` değişkeninden bulur. Örnek: `TQ_KUYRUK=agentix-plane-corecore`.

- `durum --ayrinti` kuyruğun durumunu yazar.
- `duraklat` yeni iş vermez. `devam` dağıtımı sürdürür.
- `durdur` çalışan işleri bekler ve kuyruğu kapatır.
- `bitir` kuyruğu hemen sonlandırır. Çalışan ajan durmaz, onu ayrıca kapatın.
- İşçiyi `kill -9 <pid>` ile kapatın. Ctrl+C çalışan ajanı da öldürür.

### Plane webhook alıcısı

Plane'de bir görev açılınca ya da değişince Plane bir haber gönderir. Bu habere webhook denir. `sinyal` servisi bu haberi alır. Servis iki corecore kuyruğuna `yenile` sinyali gönderir. Kuyruk boştaysa yeni görevi böyle görür.

Servisin kuralları şunlardır:

- Servis Plane'in imzasını denetler. İmza `X-Plane-Signature` başlığındadır. İmzası tutmayan istek 401 alır ve sinyal gitmez.
- idpass görevinin olayı Temporal 1'deki idpass kuyruğuna sinyal gönderir. corecore görevinin olayı iki sunucudaki corecore kuyruğuna gönderir. corecore-web görevinin olayı Temporal 1'deki corecore-web kuyruğuna gider. Silme olayı sinyal göndermez.
- Temporal'a ulaşılamazsa servis yine 204 döndürür. Plane üst üste hata alan webhook'u kapatır.
- Zamanlayıcı ve yoklama yoktur.

Kurulum için şu adımları izleyin:

1. `/opt/mo-temporal/.env` dosyasına `CORECORE_PROJE_KIMLIGI` ve `IDPASS_PROJE_KIMLIGI` değerlerini yazın. Değerler Plane'deki iki projenin kimliğidir.
2. `gizli/plane-webhook.sir` dosyasına rastgele bir sır yazın. Dosyanın sahibi 65534, izni 400 olur.
3. Plane'in ayar dosyasına `WEBHOOK_ALLOWED_IPS=<sunucunun Tailscale adresi>/32` satırını ekleyin. Plane özel ağ adresine başka türlü haber göndermez.
4. Plane'in `api` ve `worker` kapsayıcılarını yeni ayarla yeniden açın.
5. Plane'de çalışma alanına bir webhook ekleyin. Adres `http://<Tailscale adresi>:8236/plane` olur. Yalnız görev olayını seçin. Sır olarak 2. adımdaki sırrı kullanın.
6. Servisi açın:

   ```bash
   cd /opt/mo-temporal && docker compose up -d --build sinyal
   ```

7. Plane'de bir görevi değiştirin. Sonra `docker compose logs sinyal` çıktısında "yenile sinyali gitti" satırını arayın.

## TaskX

TaskX, görev kuyruğunun Türkçe ilerleme uygulamasıdır. Kodu `taskx/` klasöründedir. TaskX telefonda okunacak biçimde yapıldı.

- Sayfanın adresi `http://<b3d Tailscale adresi>:8234` olur. Adres yalnız Tailscale ağından açılır.
- TaskX kuyrukları Temporal'dan okur. İzleyici dosyayı yenileyince TaskX sayfayı yeniden hazırlar.
- TaskX önce izleyicinin PR kaydına bakar. Kayıt eskirse TaskX GitHub'a sorar.
- Sayfa açık kaldıkça tarayıcı sayfayı her dakika yeniler. Sunucuda zamanlanmış iş yoktur.
- Sayfa yalnız okur. Sayfadan kuyruk durdurulamaz ve görev değiştirilemez.
- Sayfa grafikleri ECharts ile çizer. İkonlar Phosphor ikon setindendir.
- Sayfa Outfit yazı tipini de kendisi sunar. ECharts Apache-2.0, Phosphor MIT, Outfit OFL-1.1 lisanslıdır.
- Üç paket derleme sırasında npm'den indirilir. Derleme, paketin SHA-256 özeti tutmazsa durur.
- iPhone ana ekranına eklenen sayfada aşağı çekince sayfa yenilenir. Safari'nin kendi hareketi orada çalışmaz. Bu yüzden sayfa bu hareketi kendisi sağlar.
- Görev penceresi, filtre veya sıralama menüsü açıkken sayfa bekler.
- Arama kutusuna yazarken veya klavyeyle gezinirken sayfa kendini yenilemez.
- Görev penceresini fareyle kapatınca sayfa sonraki dakikada yenilenir.
- “Yenilemeyi durdur” düğmesi otomatik yenilemeyi kapatır.
- Sayfa başka bir siteye istek göndermez. Grafik kitaplığı ve ikonlar aynı kapsayıcıdan gelir.

Sayfa görev başlıklarını `basliklar.json` dosyasından okur. Bu dosya görev kimliğini görev başlığına eşler. Dosya depoya girmez. Dosyayı `/opt/mo-temporal/basliklar.json` yoluna koyun.

### TaskX bağlantıları

Tarayıcı, seçimi değiştirince adresi günceller. TaskX aynı verileri tekrar indirmez.
Kopyalanan bağlantı başka bir sekmede de çalışır. Ekran metinleri Türkçe kalır.

| Seçim | Adres örneği |
| --- | --- |
| Takvimde bir günün kalan işleri | `/?view=calendar&period=day&date=2026-12-30&metric=remaining` |
| İki durumdaki görevler | `/?view=list&status=queued&status=blocked` |
| Tarihe göre sıralı ikinci sayfa | `/?view=list&sort=created&direction=desc&page=2` |
| Engelli görevlerin sütunu | `/?view=kanban&lane=blocked` |
| Saatlik geçmiş | `/?view=overview&details=hours` |
| Kuyruklar | `/?view=queues` |
| Ürüne ve duruma göre sayılar | `/?view=pivot&row=product&column=status` |

Görev bağlantısı `task` ve `taskProduct` alanlarını taşır.
Birden fazla değer için aynı filtre adını tekrarlayın.
Ürün ve hesap adları korunur. Arama metni tarayıcı geçmişinde görünür.
Görev içeriği ve erişim anahtarları adrese eklenmez.

TaskX yalnız GET isteklerine yanıt verir. POST ve PUT işlemi yoktur.
Tarayıcı ek verileri gerektiğinde `/sections/overview.json` ve `/sections/queues.json` üzerinden alır.
`version` değeri o sayfanın verilerini seçer.
Özel ağ erişimi korunur. Sayfa, arama motorlarından içeriği dizine eklememelerini ister.

### Saatlik ölçümler

TaskX, Plane'de tamamlanan her görevi bir kez sayar. Yeniden açılan görev son hesaptan çıkar.
Son 60 dakika ve son 24 saat kayan aralıklardır. Saatlik geçmiş, Türkiye saatine göre biten saatleri gösterir.
Ana dala giren görev sayısı ayrı ölçülür. Başlangıç değerini `TQ_HIZ_BASLANGIC` belirler.
TaskX geçerli ölçümleri saklar. Kaynak hatasında o ölçümü atlar.

Hüseyin Cengiz kurulumdan önce `sunucu/temporal` klasöründe şu komutu çalıştırır.

```sh
install -d -m 0700 -o 65534 -g 65534 olcum
python3 -IB -m unittest discover -s tests -p 'test_taskx*.py'
```

TaskX açılışta ve izleyici `sureler.json` dosyasını yazınca ölçer.
Tarayıcı kapalıyken de aynı kayıt sürer. Linux bu değişikliği bildiremezse sayfa açıldığında ölçüm yapılır.
`TQ_HIZ_DB` yalnız TaskX'in yazabildiği `/olcum/hiz.db` dosyasını gösterir.
Hüseyin Cengiz iki ayrı ölçümde `olcum` tablosunun büyüdüğünü doğrular.

### Plane görünümü

[Beş kullanım senaryosu](taskx/KULLANIM.md) günlük kontrolü ve görev bulmayı anlatır.

TaskX açılınca “Takvim” sekmesinde bu ay görünür.
Aynı sayfada “Kanban”, “Liste”, “Genel bakış”, “Kuyruklar” ve “Pivot” sekmeleri bulunur.
Altı sekmenin simgeleri her ekranda tek sırada görünür.
“Pivot” görevleri iki alana göre sayar. Bir sayıya dokununca ilgili görevler açılır.
Filtredeki sayı, aramanıza ve diğer seçimlerinize uyan görevleri gösterir.
Fareyi simgenin üzerine getirince sekmenin adı görünür.
Takvim günleri dar ekranda alt alta sıralanır.
Günlerin sayıları aynı sütunlarda kalır.

- “Takvim” sekmesinde günü seçin. “Hafta” düğmesi o haftayı açar.
- Renkli bir sayıya dokunun. TaskX o günün ilgili görevlerini gösterir.
- Arama kutusuna görev kodunu veya adını yazın.
- Ürün, durum, seviye, hesap, kuyruk ve kaynak filtrelerini birlikte kullanabilirsiniz.
- “Kuyruklar” bölümünde yalnız ürün filtresi geçerlidir.
- “Liste” sekmesinde sütun başlığına basınca sıralama değişir.
- Telefonda “Kanban” sekmesini açın. Görmek istediğiniz durumu seçin.
- Göreve dokunun. TaskX ayrıntıları ayrı bir pencerede gösterir.
- “Kapat” düğmesi sizi seçtiğiniz göreve döndürür.
- “Liste” ve “Gün” görünümlerinde de aynı pencere açılır.
- Sekmeler arasında geçiş yapınca “Liste” son sayfanızı korur.
- “Kanban” daha önce açtığınız ek kartları da gösterir.
- Arama veya filtre değişirse sayfa ve kart sayısı başa döner.
- “Genel bakış” bölümünde kodun ana dala girip girmediğini görebilirsiniz.
- Tarayıcıdaki geri düğmesi önceki görünüme döner.
- Sayfa yenilenince görünüm ve geçerli filtreler korunur.
- Kuyrukları `compose.yaml` dosyasındaki `TQ_KUYRUKLAR` ayarı belirler.
- Görevin durumu Plane, Temporal ve GitHub bilgisinden bulunur. Çalışan görevi ve hesabı Temporal verir.
- Görev PR'ı birleşince "Ana dalda" sayılır. Arşivdeki görevler de "Ana dalda" sayılır. Plane'de yalnız kodu ana dalda olan görevler arşivlendi.
- Sayfa Plane'i dakikada en çok bir kez okur. GitHub'ı 5 dakikada en çok bir kez okur.
- Bir kuyruk yanıt vermezse sayfa nedenini yazar. Öteki ürün görünmeye devam eder.

#### Durum grupları

Sayfa her görevi tek bir gruba koyar. Renkli şerit, sayı listesi ve seviyeler aynı sırayı kullanır.

| Grup | Görev durumları | Yayına hazırlık durumları |
| --- | --- | --- |
| Bitti | Ana dalda | Tamamlandı |
| Sürüyor ya da sırada | Birleşme bekliyor, Başladı, Sırada | Kabul bekliyor, Birleşme bekliyor, Başladı, Sırada |
| Bakılması gerek | Engelde, PR kapandı, PR bulunamadı, Durum doğrulanamadı | Engelde, Durum doğrulanamadı |
| İptal edilenler | İptal edildi | İptal edildi |

- "Bitti" grubunun sayısı, kodu ana dalda olan görevlerin sayısıdır.
- "PR bulunamadı" durumunda görev Plane'de bitmiş görünür. Sayfa bu görevin PR'ını bulamaz. Bu yüzden görev "Bitti" sayılmaz.
- "Başladı" durumundaki görevde şu an ajan çalışmıyor olabilir. Yayına hazırlık maddesinde ise ajan çalışır.
- Bir grupta tek durum varsa sayı yalnız grup başlığında yazar.
- GitHub okunamazsa sayfa bunu toplam sayının yanında yazar. Bütün grupların sayısı o sırada yanlış olabilir.
- Boş grup 0 sayısıyla görünür. Böylece grupların yeri değişmez.
- Toplam ilerleme, yayına hazırlık maddelerini saymaz.
- Grup adları kodda `DURUM_GRUPLARI` listesindedir. Her durumun grubu `GOREV_DURUMLARI` ve `YAYIN_DURUMLARI` listelerinde yazar.

Plane görünümü aşağıdaki dosyaları kullanır. Bu dosyalar depoya girmez.

1. `/opt/mo-temporal/gorevler.json` dosyası onaylı görevlerin listesidir. Her görevde `kimlik`, `baslik` ve `asama` alanı bulunur.
2. `/opt/mo-temporal/gizli/plane.anahtar` dosyası Plane anahtarıdır. Klasörün izni 700 olur. Dosyanın sahibi 65534 olur. Dosyanın izni 400 olur.
3. `/opt/mo-temporal/arsiv/arsiv.json` dosyası arşivdeki görevlerin bitiş zamanını tutar. İlk kurulumda ve arşiv değişince `sh taskx/arsiv_disa.sh` komutunu çalıştırın.

### Takvim

Her gün Türkiye saatiyle gece yarısında başlar.

- Mavi “Eklenen” sayısı o gün açılan görevleri gösterir.
- Yeşil “Biten” sayısı o gün tamamlanan görevleri gösterir.
- Turuncu “Kalan” sayısı gün sonunda açık olan görevleri gösterir.
- Bugünün sayısı son kayda kadar geçen süreyi kapsar.
- Önceki günlerden kalan açık görevler de toplama girer.
- TaskX iptal edilen görevleri açık görevlerden çıkarır. İptalleri bitenlere eklemez.
- Görev yeniden açılınca kalan sayı artar. Önceki bitiş günü korunur.
- TaskX aynı görevi seçili dönemde her ölçü için bir kez sayar.
- Bu yüzden aylık biten sayısı günlük sayıların toplamından farklı olabilir.
- Takvim arşivi ve yayın maddelerini de içerir. GitHub işlemleri sayıyı değiştirmez.
- Saatlik geçmiş yalnız hâlen tamamlanmış görevlerin son kapanışını sayar.

Hüseyin Cengiz önce `taskx` kaynaklarını sunucuya aktarır.
TaskX, Plane veritabanına bağlanmaz.
Sunucu, Plane geçmişini yalnız okur. Kayıt, görev başlıklarını ve durumlarını içerir.
Görev açıklamaları, yorumlar ve kullanıcı alanları bu kayda girmez.
Takvim, liste ve Kanban aynı kaydı kullanır.
Kayıt dört dakikadan eskiyse TaskX görevleri yeniden Plane'den ister.
Plane yanıt vermezse TaskX son kaydı gösterir. Yeni saatlik ölçüm yazmaz.
İzleyici yeni veri yazınca sunucu geçmişi yeniler. Zamanlanmış iş yoktur.
Eksik veya tutarsız kayıt önceki dosyanın yerini almaz.

```sh
cd /opt/mo-temporal
install -m 0644 taskx/taskx-hareket.path taskx/taskx-hareket.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now taskx-hareket.path
systemctl start taskx-hareket.service
systemctl is-active taskx-hareket.path
stat arsiv/hareket.json
```

Hüseyin Cengiz sonraki olayda dosyanın değiştiğini doğrular.
`TQ_HAREKET` değişkeni bu dosyanın kapsayıcıdaki yoludur.
Geçmiş okunamazsa eski takvim yalnız hâlen bitmiş görevleri gösterir.

Plane'in açık API'si arşivdeki görevleri vermez. Bu yüzden arşiv ayrı bir dosyadan okunur. Görev arşivledikten sonra `b3d` üzerinde şu komutu çalıştırın:

```bash
sh /opt/mo-temporal/taskx/arsiv_disa.sh
```

Betik zamanlanmaz. Bu ayrı kayıt, saatlik geçmişi ve eski takvimi besler.

Proje sahibi 25 Aralık 2026 Cuma günü bir karar verdi. Plane'de görev arşivleyen ajan betiği aynı işte çalıştırır. Örneğin ajan 10 görevi arşivler. Ajan sonra betiği çalıştırır ve kayıt sayısını raporuna yazar.

Sayfayı kurmak için `b3d` üzerinde şu komutu çalıştırın:

```bash
cd /opt/mo-temporal && docker compose up -d --no-deps --build taskx
```

## Testler

```bash
cd sunucu/temporal
python -I -m unittest discover -s tests
```

Testler Temporal'ın yerel deneme sunucusunu kullanır. Bu sunucu ilk koşuda indirilir.

TaskX tarayıcı testi için Playwright ve tarayıcıları gerekir.
`TASKX_URL` değişkenine deneme adresini yazın.
Takvimde bugün için görev kaydı bulunmalıdır.
Test sayfayı yalnız okur. Test 320 pikselden başlayarak yedi ekran genişliğini dener.
Test kartın üzerine gelince rengin değiştiğini doğrular.
Ayrıntı penceresi açılınca kartın boyu değişmemelidir.
Test ayrıca ekran boyutuna ve seçilen sekmeye göre indirilen dosyaları denetler.

```sh
cd sunucu/temporal
for motor in chromium firefox webkit
do
    node tests/taskx_tarayici.mjs "$TASKX_URL" "$motor" || exit 1
done
```
