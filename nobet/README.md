# Nöbet betikleri

Bu klasör havuz nöbetinin betiklerini tutar. Nöbeti Team SAFe RTE çalıştırır. Nöbet orkestratör oturumuna bağlı değildir.

Tasarım AJA-4267 işindedir. Yetki kararı AJA-4268 işindedir.

## Dosyalar

- `nobet.py` nöbetin giriş betiğidir.
- `baglanti_karti_reddet.py` gereksiz "Connect Anthropic" kartını reddeder.
- `kota_beklemesi_ac.py` Paperclip'in beklettiği ajanları açar.
- `../orkestrator/olu_calisma_kapat.cjs` ölü çalışma kayıtlarını kapatır. Nöbet bu dosyayı bu yoldan çağırır. İkinci kopya yoktur.
- `paperclip_baglanti.py` ortak bağlantı kodunu tutar.
- `tests/` klasöründe testler ve sahte Paperclip vardır.

## Çalıştırma

RTE nöbeti ön planda çalıştırır:

```bash
python3 -I nobet/nobet.py
```

Betik on dakikada en çok bir kez iş yapar. Daha erken çağrı hemen döner. `--zorla` bu beklemeyi atlar.

Betik zamanlanmış iş kurmaz. Betik arka planda süreç bırakmaz.

"DİKKAT" ile başlayan satır bir iş bildirir. Bu satırı nöbet işine yazın.

## Ortam değişkenleri

Bütün yollar ortam değişkeniyle verilir. Depoda şifre ve anahtar yoktur.

| Değişken | Anlamı | Varsayılan |
| --- | --- | --- |
| `PAPERCLIP_DB_URL` | Veritabanı bağlantı adresi. Ölü çalışma adımı için zorunludur. | yok |
| `PAPERCLIP_PG_MODULE` | Node `pg` modülünün yolu. Ölü çalışma adımı için zorunludur. | yok |
| `OLU_CALISMA_MIN_SANIYE` | Ölü çalışma adımı yalnız bu kadar saniyeden eski kayıtlara bakar. | `180` |
| `OLU_CALISMA_SURE` | Ölü çalışma adımının süre sınırı (saniye). | `120` |
| `PAPERCLIP_API` | Paperclip API adresi. | `http://127.0.0.1:3100/api` |
| `PAPERCLIP_COMPANY_ID` | Bu şirketin kimliği. Kart betiği yalnız bu şirketin kartına bakar. | yok |
| `NOBET_DURUM_DIR` | Durum, kilit ve günlük dosyalarının klasörü. | `~/.config/claude-denetim/nobet` |
| `CLAUDE_HAVUZ_DIR` | Havuz klasörü. İşaret dosyaları bunun `durum/` klasöründedir. | `~/.config/claude-denetim/paperclip/claude-havuz` |
| `NOBET_SINIR` | 01 hesabı için raporda gösterilen sınır. | `0.58` |
| `NOBET_HESAPLAR` | Raporlanan hesaplar. | `01 02 03 04 05 06` |
| `NOBET_YUK_SINIR` | Bu yükte hiçbir istek gönderilmez. | `36` |
| `KOTA_AC_DENEME`, `KOTA_AC_SURE` | Elle çalıştırma deneme sayısı ve bekleme saniyesi. | nöbette 1 ve 330 |

`PAPERCLIP_DB_URL` adresini günlüğe ve komut satırına yazmayın. Betik adresi alt sürece ortam değişkeniyle verir.

## Sınır adımı

Nöbet 01 hesabını ölçmez. Hesabı açmaz ve kapatmaz. Bu işleri havuz yapar.

Nöbet yalnız havuzun iki dosyasını okur:

- `01.dolu` dosyasında kapanış bitiş saati vardır.
- `01.olcum` dosyasında son ölçüm vardır.

`01.olcum` dosyasının beklenen biçimi şudur:

```json
{"oran": 0.42, "yenilenme": 1764550200, "durum": "allowed"}
```

Oran sınırdaysa ve hesap açıksa nöbet "DİKKAT" yazar.

## Ölü çalışma adımı

Ölü çalışma kaydı şudur: Paperclip kaydı "running" der. Ama kaydın süreci artık yoktur.

1. Nöbet `olu_calisma_kapat.cjs --apply` komutunu ön planda çalıştırır. Komutun süre sınırı vardır.
2. Betik yalnız `OLU_CALISMA_MIN_SANIYE` kadar eski kayıtlara bakar.
3. Betik yalnız süreci ölmüş kaydı Paperclip API ile iptal eder. Canlı sürecin kaydına dokunmaz.
4. Kapatılan her kayıt nöbet günlüğüne yazılır.
5. Adım hata verirse nöbetin diğer adımları yine çalışır.

Betik veritabanını yalnız okur. `--apply` verilmezse yalnız listeler. Bağlantı adresi `PAPERCLIP_DB_URL` değişkeninden gelir. Şifre kodda yoktur.

## Yetki ve güvenlik

Betikler Paperclip'e kimlik göndermez. Yerel Paperclip bu çağrıları yönetim kurulu sayar. Bu durum SecOps kararıyla kabul edildi.

Veritabanı yalnız okunur:

1. Betik yalnız tek bir `SELECT` sorgusu çalıştırır.
2. Değerler parametreyle verilir. Örneğin `$1` kullanılır.
3. Sorgu salt okunur bir işlem içinde çalışır. İşlem sonunda geri alınır.

Yazma işleri yalnız Paperclip API ile yapılır.

Kart adımı (`cards_step`), şirketin işlerini Paperclip API üzerinden sayfa sayfa okur.
Betik her işin kartlarını ve her uygun kartın kaynak çalışmasını API ile okur.
Bu adım `PAPERCLIP_DB_URL` ve `PAPERCLIP_PG_MODULE` istemez.

Kota beklemesi adımı (`release_step`), her ajanın çalışmalarını Paperclip API üzerinden okur.
Bu adım veritabanı ayarı istemez.
Paperclip her ajan için en çok 1.000 çalışma gösterir.
Liste doluysa nöbet, listenin son 24 saati kapsayıp kapsamadığına bakar.
Bu süre, bir günlük çalışma yoğunluğunda yakın kayıtların listede kalmasını ölçer.
Liste 24 saati kapsamıyorsa bazı yakın beklemeler dışarıda kalabilir.
Nöbet bu durumda “DİKKAT” yazar.
Bekleyen iş listede görünüyorsa nöbet liste doluyken de işleme devam eder.
Nöbet, var olan bir elle çalıştırmayı önce kullanır.

Kart betiği bir kartı reddetmeden önce şunlara bakar:

1. Kartın `sourceRunId` alanındaki çalışma bulunmalıdır.
2. O çalışmanın hata kodu `claude_auth_required` olmalıdır. Hata metni sınır hatası olmalıdır.
3. Kartın `payload.serviceSlug` değeri `anthropic` olmalıdır.
4. Kart ve kaynak çalışma aynı işe ve bu şirkete ait olmalıdır.
5. API, çalışmanın hata kodunu göstermelidir.

Koşullardan biri tutmazsa betik kartı reddetmez. Betik "INCELE" yazar. Betik reddettiği her kartın kimliğini günlüğe yazar.

## Testler

```bash
python3 -I -m unittest discover -s nobet/tests
```

Testler gerçek Paperclip, gerçek veritabanı ve gerçek hesap kullanmaz. Sahte Paperclip test içinde açılan küçük bir HTTP sunucusudur.
