# Paperclip bekçisi

Bu klasör Paperclip sunucusunu ayakta tutar.

## Sorun neydi?

Paperclip bazı durumlarda kendini bilerek kapatır. Örneğin bilgisayar uykudan uyanınca sunucu veritabanı kilidini yenileyemez ve kapanır. Sunucuyu yeniden açan bir şey yoktu. Sunucu kapalı kalıyordu.

İkinci bir sorun daha vardı. Sunucu, kendisini başlatan oturumun ortam değişkenlerini alıyordu. Sunucu bu değişkenleri bütün ajanlara aktarıyordu. Örneğin ajanların düşünme düzeyi, sunucuyu açan oturumdan geliyordu.

## Çözüm

- `run.sh` sunucuyu ön planda çalıştırır. Betik ayarları tek bir dosyadan okur.
- Bekçi, betik bitince betiği yeniden başlatır. macOS'ta bekçi `launchd` aracıdır. Linux'ta bekçi `systemd` ya da Docker'dır.
- Bekçi belli bir saatte çalışmaz. Bekçi zamanlanmış iş değildir.
- Betik, başka bir Claude oturumuna ait değişkenleri siler.
- Kapıda çalışan başka bir sunucu varsa betik bekler. İki sunucu aynı anda açılmaz.
- Sunucu açılınca betik ölü çalışma kayıtlarını kapatır. Bu kuralın adı L-1'dir.
- Sunucu açılınca betik "duraklatmada asılı" ajanları da açar. Bu kuralın adı L-2'dir.

## Ölü çalışma kaydı nedir?

Paperclip her ajan çalışması için bir kayıt tutar. Sunucu çökerse bazı kayıtlar "çalışıyor" görünür. Oysa o kaydın süreci artık yoktur. Paperclip bu ajana yeni çalışma başlatmaz.

Sunucu yanıt verince `run.sh` şu işi yapar:

1. Betik `olu_calisma_kapat.cjs --apply` komutunu çalıştırır.
2. Süreci olmayan kayıt kapanır. İş kuyruğa döner.
3. Süreci olan kayıt açık kalır.

`olu_calisma_kapat.cjs` iki ortam değişkeni ister: `PAPERCLIP_PG_MODULE` ve `PAPERCLIP_DB_URL`. İkisini yerel ayar dosyasına yazın. Değişken yoksa betik açık bir hatayla çıkar. Sunucu yine açılır.

Karar yalnız sürecin var olup olmadığına göre verilir. Bu kuralda süre sınırı yoktur. Kural bütün ajanları kapsar.

Kapatma başarısız olursa sunucu yine çalışır. Betik hatayı bekçi kaydına yazar. Örneğin "recovery failed" satırı yazılır.

## Duraklatmada asılı ajan nedir?

Bir ajan kota sınırına takılabilir. O zaman Paperclip ajanın çalışmasını iptal eder. Bu iptal, işletim sistemi süreci hiç başlamadan olur. Böyle bir iptal kaydı "iş durdu mu" denetimini kalıcı olarak "durmadı" yapar.

Sonra bir yetkili bu ajanı duraklatmak isterse ajan duraklatmayı hiç bitiremez. Ajan "duraklatılıyor" durumunda kalır. Paperclip bu duruma `pausing` der. Ajan her saniye yeniden dener ve deneme sayısı büyür. Ajan hiçbir iş yapmaz. Sunucu yeniden başlasa bile bu durum geçmez. Çünkü engel bellekte değil, veritabanı satırındadır.

`pausing` durumundan çıkmak için desteklenen bir API komutu yoktur. Sürdürme komutu yalnız `paused`, `ready` ve `resuming` durumundan geçerlidir. Bu yüzden tek çözüm, yetkilinin elle uyguladığı düzeltmedir. Betik ajanın lifecycle satırını sağlıklı "idle/ready" durumuna döndürür. Betik `lifecycle_version` değerini 1 artırır. Böylece eski sürümle dönen takılı döngü, bir sonraki yazmada başarısız olur ve durur.

Sunucu yanıt verince `run.sh` şu işi yapar:

1. Betik `pausing_kurtar.cjs --apply` komutunu çalıştırır.
2. Betik `pausing` durumunda ve deneme sayısı yüksek olan ajanları bulur.
3. Betik bu ajanların lifecycle satırını sıfırlar ve ajanı hazır duruma getirir.

Betik yalnız derin biçimde asılı ajanı açar. Eşik deneme sayısıdır. Varsayılan değer 120'dir. `PAUSING_EN_AZ_DENEME` değişkeni bu eşiği değiştirir. Normal bir duraklatma birkaç denemede biter. Bu yüzden betik normal duraklatan ajana dokunmaz. `--apply` olmadan betik yalnız listeler, hiçbir satırı değiştirmez.

`pausing_kurtar.cjs` iki ortam değişkeni ister: `PAPERCLIP_PG_MODULE` ve `PAPERCLIP_DB_URL`. Açma başarısız olursa sunucu yine çalışır. Betik hatayı bekçi kaydına yazar.

## Dosyalar

- `run.sh` dosyası sunucuyu başlatan betiktir.
- `orkestrator/olu_calisma_kapat.cjs` dosyası ölü çalışma kayıtlarını kapatır (L-1).
- `orkestrator/pausing_kurtar.cjs` dosyası duraklatmada asılı ajanları açar (L-2).
- `paperclip.env.example` dosyası bir ayar dosyası örneğidir.
- `macos-launchd.plist.ornek` dosyası macOS bekçi tanımının örneğidir.
- `linux-systemd.service.ornek` dosyası Linux bekçi tanımının örneğidir.
- `tests/test_run.py` dosyası `run.sh` betiğinin testlerini içerir.
- `tests/test_pausing_kurtar.py` dosyası L-2 betiğinin testlerini içerir.

## macOS kurulumu

`launchd`, `~/Documents` altındaki betiği okuyamaz. Bu yüzden canlı kopya `~/.local/share/metapaperclip` klasöründe durur.

1. `run.sh` dosyasını `~/.local/share/metapaperclip` klasörüne kopyalayın. `orkestrator/olu_calisma_kapat.cjs` ve `orkestrator/pausing_kurtar.cjs` dosyalarını da aynı klasöre kopyalayın.
2. `paperclip.env.example` dosyasını aynı klasöre `paperclip.local.env` adıyla kopyalayın ve düzenleyin.
3. `macos-launchd.plist.ornek` dosyasını `~/Library/LaunchAgents/com.metaops.paperclip.plist` adıyla kopyalayın. `HOME_DIR` yazan yerlere ev klasörünüzü yazın.
4. Servisi yükleyin:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.metaops.paperclip.plist
```

## Günlük kullanım

Sunucuyu yeniden başlatmak için:

```bash
launchctl kickstart -k gui/$(id -u)/com.metaops.paperclip
```

Sunucunun durumunu görmek için:

```bash
curl http://127.0.0.1:3100/api/health
```

Bekçiyi kaldırmak için:

```bash
launchctl bootout gui/$(id -u)/com.metaops.paperclip
```

## Testler

```bash
python3 -I -m unittest discover -s paperclip/tests
```

Testler sahte bir sunucu kullanır. Testler gerçek Paperclip'e dokunmaz.

## Engel raporu

Betik, en çok açık işi bekleten 10 engeli gösterir. Her satırda iş numarası ve bekleyen iş sayısı yer alır.

```sh
python3 -I paperclip/blocker_graph.py
```

Betik, adresi `PAPERCLIP_API_URL` ve şirket kimliğini `PAPERCLIP_COMPANY_ID` değişkeninden alır.
Bu değerleri `--url` ve `--company` seçenekleriyle de verebilirsiniz.
API anahtarı gerekiyorsa betik `PAPERCLIP_API_KEY` değişkenini kullanır.
Hesap, şirketin iş listesinin tamamını okuyabilmelidir.

Betik yalnız okuma isteği gönderir. Bir engel aynı işe birkaç yoldan ulaşırsa betik o işi bir kez sayar.
Betik, `done` ve `cancelled` durumundaki işleri bağlantıdan çıkarır.
Bir döngüde betik engelin kendisini saymaz. Sayılar eşitse iş numarasına göre sıralar.

```sh
python3 -I -B -m unittest discover -s paperclip/tests -p test_blocker_graph.py
```

## İş sırası ölçümü

`is_sirasi_olc.py` aracı iş sırası kuralının altı sayısını ölçer. Kaynak AJA-6848 işindeki "karar" belgesidir. Belgenin 6. bölümü bu sayıları sayar. Araç AJA-6898 işinde yazıldı.

```sh
python3 -I paperclip/is_sirasi_olc.py
```

- Araç Paperclip adresini `PAPERCLIP_API_URL` değişkeninden alır.
- Araç şirket kimliğini `PAPERCLIP_COMPANY_ID` değişkeninden alır. Anahtarı `PAPERCLIP_API_KEY` değişkeninden alır.
- Araç görev panosunu frappesetup kopyasının `origin/main` dalından okur. Kopyanın yolunu `FRAPPESETUP_DEPO` değişkeni ya da `--frappesetup` seçeneği verir. Araç `git fetch` yapmaz.
- Açık PR sayılarını `gh pr list` komutu verir.
- Araç her sayının altına sayım kuralını yazar.
- Bir PR işi kod işinden düşük öncelikteyse araç "DİKKAT" yazar.

Araç varsayılan olarak yalnız okur. `--duzelt` bayrağı açık PR işlerinin önceliğini "high" yapar.

- Bayrak "critical" ve "high" işlere dokunmaz. Bayrak önceliği hiç düşürmez.
- Bayrak bir çalışmada en çok 20 işe yazar. Önce küçük numaralı iş yazılır.

```sh
python3 -I -B -m unittest discover -s paperclip/tests -p test_is_sirasi_olc.py
```

## Bekleme kuralı betiği

`bekleme_kurali_ekle.py` betiği "Bekleme kuralı" bölümünü ajan dosyalarına ekler. Kaynak işler AJA-3467 ve AJA-3479 kayıtlarıdır.

- Kuralın metni `kurallar/bekleme-kurali.md` dosyasındadır. Betik metni yalnız bu dosyadan alır.
- Betik hedefleri Paperclip ajan listesinden alır. Betik yol ya da joker kalıbı kabul etmez.
- Betik varsayılan olarak deneme kipinde çalışır. Deneme kipi hiçbir dosyayı değiştirmez.
- Yazmak için `--yaz` bayrağını verin. Betik önce her dosyanın yedeğini alır.
- Betik eski 3. maddeyi yalnız tam metin eşleşirse değiştirir. Eşleşme yoksa betik dosyayı atlar ve rapora `eslesme-yok` yazar.
- Eski 3. maddenin iki tam biçimi vardır. İkinci biçim şu cümleyle biter: "Örneğin açık kalan bir test sunucusunu kapatın."
- "İş devri kuralı" bölümünde "arka planda" geçen satır olmayabilir. O zaman betik 3. maddeye dokunmaz. Betik yalnız yeni bölümü ekler.

Deneme kipini şöyle çalıştırın:

```bash
python3 -I paperclip/bekleme_kurali_ekle.py --fark
```

Testleri şöyle çalıştırın:

```bash
python3 -I -B -m unittest discover -s paperclip/tests -p test_bekleme_kurali_ekle.py
```

## Kesin kurallar betiği

`kesin_kurallar_ekle.py` betiği dört ortak kural bölümünü ajan dosyalarına ekler. Kaynak işler AJA-6888 ve AJA-7225 kayıtlarıdır.

- İş sırası kuralının metni `kurallar/is-sirasi-kurali.md` dosyasındadır.
- Talep yolu kuralının metni `kurallar/talep-yolu-kurali.md` dosyasındadır.
- P3 bulgu kuralının metni `kurallar/p3-bulgu-kurali.md` dosyasındadır.
- Standart uyumu kuralının metni `kurallar/standart-uyumu-kurali.md` dosyasındadır.
- Betik metni yalnız bu dört dosyadan alır.
- Aynı dört dosya `talimat/sablon/` klasöründe de durur. Talimat testi iki kopyanın aynı olduğunu denetler.
- Bir kural metnini değiştirirseniz iki kopyayı birlikte değiştirin.
- Betik hedefleri Paperclip ajan listesinden alır. Betik yol ya da joker kalıbı kabul etmez.
- Betik yeni bölümleri dosyanın sonuna ekler.
- Bölüm dosyada zaten varsa betik o bölümü ikinci kez eklemez. Bu dosya rapora `zaten-var` olarak yazılır.
- Betik varsayılan olarak deneme kipinde çalışır. Deneme kipi hiçbir dosyayı değiştirmez.
- Yazmak için `--yaz` bayrağını verin. Betik önce her dosyanın yedeğini alır.
- Yol denetimi, yedek ve güvenli yazma `bekleme_kurali_ekle.py` betiğinden aynen gelir.

Deneme kipini şöyle çalıştırın:

```bash
python3 -I paperclip/kesin_kurallar_ekle.py --fark
```

Testleri şöyle çalıştırın:

```bash
python3 -I -B -m unittest discover -s paperclip/tests -p test_kesin_kurallar_ekle.py
```

## Legacy maliyet kaydı düzeltmesi

Bu bölüm AJA-6344 işinde eklendi. Bulgu AJA-6265 kaydındadır.

### Sorun

Paperclip her çalışmanın maliyetini bir kayda yazar. Bazı çalışmalar kesilir. Kesilen çalışmanın son kullanım bilgisi hiç gelmez.

Paperclip 2026.1117.0 bu durumda 10 dakika bekler. Süre dolunca bilinen kullanımı kayda yazar. Paperclip bunu yalnız `native` çalışmalarda yapar.

Bizim ajanlarımız `legacy` kipinde çalışır. Kesilen `legacy` çalışma hiç kayda geçmez. Çalışmanın bütçe ayırması da açık kalır.

### Betik ne yapar?

`legacy_maliyet_duzelt.cjs` betiği tek seferlik bir düzeltmedir.

1. Betik takılı `legacy` çalışmaları bulur. Çalışma en az 10 dakika önce bitmiş olmalıdır.
2. Betik her çalışmaya bir işaret koyar. İşaret "kullanım bilgisi alınamadı" anlamına gelir.
3. Paperclip işaretli çalışmayı kendi koduyla kayda yazar. Ayırmayı da aynı anda kapatır.
4. Betik, çalışması zaten kapanmış açık ayırmaları da kapatır.

İşaretli çalışmada `accountingManualRepair` alanı bulunur. Bu alan düzeltmenin kaynağını gösterir.

### Nasıl çalıştırılır?

Betik varsayılan olarak yalnız okur. Veriye yazmaz. Ne yapacağını ekrana yazar.

```bash
node paperclip/legacy_maliyet_duzelt.cjs
```

Veriye yazmak için `--uygula` seçeneği gerekir. Canlı veride bu adımı yalnız DevOps yapar. DevOps bu adımı onaydan sonra yapar.

```bash
node paperclip/legacy_maliyet_duzelt.cjs --uygula
```

`--bekleme-dk` seçeneği bekleme süresini uzatır. Değer en az 10 olur.

### Testler

Betiğin testleri sahte bir veritabanıyla çalışır:

```bash
node --test paperclip/tests/legacy_maliyet_duzelt.test.cjs
```

Paket testi yerel Paperclip paketinin kendi kodunu dener. Test paketi değiştirmez. Test geçici bir veritabanı açar. Canlı veritabanına dokunmaz. Paket yoksa test atlanır.

```bash
node --test paperclip/tests/legacy_maliyet_paket.test.mjs
```

Paketteki hata bilinen hata olarak işaretlidir. Paket hatayı düzeltirse bu test geçer. O zaman işaret kaldırılır.

## Ajan maliyet raporu

`python3 -I paperclip/maliyet/maliyet_raporu.py` son 7 günü raporlar.
Farklı bir aralık için `--days 14` gibi bir değer verin.
Rapor her ajan için ham ve düzeltilmiş dolar toplamını gösterir.
Bu tutarlar liste fiyatına dayanan tahminlerdir.

PostgreSQL istemci kitaplığı `libpq` sistemde bulunmalıdır.
Gerekirse `PAPERCLIP_LIBPQ` değişkenine kitaplığın tam yolunu verin.
Kitaplık, sunucu ayarlarını `PGHOST`, `PGPORT`, `PGDATABASE` ve `PGUSER` değişkenlerinden okur.
Parola gerekiyorsa mevcut `.pgpass` dosyasını kullanın.
Araç veritabanını salt okuma kipinde açar.

Birim testi için `python3 -I -B -m unittest discover -s paperclip/tests -p test_maliyet_raporu.py` komutunu çalıştırın.
