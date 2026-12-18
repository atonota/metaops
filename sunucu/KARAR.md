# Agentix: ajan hattının yığın kararı

Projenin adı Agentix'tir. Adı proje sahibi 18 Aralık 2026 Cuma günü verdi. Agentix, ajan ekiplerinin çalıştığı altyapıdır. Agentix bir ürün kodu değildir.

Bu not Agentix'in hangi araçlarla kurulacağını yazar. Kararı proje sahibi 17 Aralık 2026 Perşembe günü ajana bıraktı. Karar deneme sonuçlarına göre güncellenir.

## Amaç

Yapay zekâ ajanları dört ekip hâlinde küçük PR'lar yazar. Hat Hetzner sunucusunda çalışır. Önceki kurulumda ajanlar her soruya yeni görev açtı. Bu hat o sorunu kuralla ve yetkiyle önler.

## Kararlar

| Katman | Karar | Neden |
| --- | --- | --- |
| Görev kaynağı | Plane, ayrı bir sunucuda | Görevin tek kaynağı olur. İki günlük sprint Plane'in döngü özelliğidir |
| Görev içi konuşma | Plane yorumları | Konuşma görevin yanında durur |
| Genel sohbet | Raven | Ekip Frappe'yi biliyor. Sohbet görevden ayrı bir yerde durur |
| İş akışı motoru | DBOS, PostgreSQL üstünde | Ek sunucu istemez. Lisansı MIT'tir. İskelette denendi ve çalıştı |
| Ajan çalıştırıcı | Sağlayıcıların resmî komut satırı araçları | Her iş ayrı kapsayıcıda koşar. Her hesabın ayrı ayar klasörü olur |
| Hesap havuzu | Bu depodaki `claude-havuz` | Araç zaten var ve hesap sınırını ölçüyor |
| Çıkış | ProPR tek birleştiricidir | Birleştirmenin tek sahibi olur |
| Pano | `atonota/safeboard` | Pano zaten var. Plane okuyucusu eklenecek |
| Kurulum | `sunucu/kur.py` | Sürümü kurar ve bozuk sürümden geri döner |
| Erişim | Özel ağ, portlar yalnız `127.0.0.1` | Servisler internete açılmaz |

### Plane ayrı sunucuda durur

Proje sahibi 18 Aralık 2026 Cuma günü bir kural koydu. Ajan sunucusunda yalnız ajanların çalıştığı altyapı durur. 1 GB'tan çok bellek isteyen araç ayrı sunucuya kurulur.

- Plane'in belgesi en az 2 çekirdek ve 4 GB bellek ister. Belge canlı kullanım için 8 GB önerir.
- Plane'in açık kaynak kurulumu 13 servis açar.
- Bu yüzden Plane ajan sunucusuna kurulmaz. Plane ayrı bir sunucuya kurulur.
- Ajanlar Plane'e özel ağ üzerinden ulaşır.
- Plane boşta yaklaşık 1,3 GB bellek kullandı. Ölçüm 18 Aralık 2026 Cuma günü boş kurulumda yapıldı.
- Ölçüm Mac üstündeki Linux sanal makinesinde yapıldı. Kullanım altındaki bellek ölçülmedi.

## Elenen seçenekler

| Seçenek | Neden elendi |
| --- | --- |
| Paperclip | Sohbet devri görev açıyor. Zamanlı uyandırma boş çalışma üretiyor |
| Temporal | Dört servis ister. Tek kişinin işletmesi zor |
| Restate | Lisansı açık kaynak değil |
| Inngest | Sunucu lisansı açık kaynak değil |
| GitHub birleştirme kuyruğu | ProPR bu kuyruğu desteklemiyor |
| Ayrı model geçidi ve ayrı izleme aracı | Bu ölçekte PostgreSQL tabloları ve pano yeter |
| Ajan başına ayrı Git kimliği | Kalıcı yazar kuralı tek kimlik ister. İz PR gövdesinde ve çalışma kaydında tutulur |

## Önceki sorunu önleyen kurallar

Her kuralın bir kapısı olur. Kapı kontrol servisinde ya da CI'da çalışır.

1. Sohbet görev açmaz. Sohbet botunun Plane anahtarı yalnız okur.
2. Görev, proje sahibi onaylayınca “hazır” olur.
3. Ekip lideri yalnız kendi görevine alt görev açar. Bir görevin en çok 5 alt görevi olur.
4. Görev ağacı en çok 2 kat olur.
5. Her ajan aynı anda tek iş yapar. Bir ekip en çok 2 açık PR tutar.
6. Ajanı yalnız yeni bir olay uyandırır. Örneğin yeni yorum ya da CI sonucu bir olaydır. Zamanlı uyandırma yoktur.
7. “Engelli” durumu yalnız bir engel kaydıyla seçilir. Engel kapanınca iş kendiliğinden açılır.
8. Bir görev en çok 2 kez el değiştirir.
9. Art arda 2 boş çalışma görevi askıya alır.
10. Bir PR en çok 5 inceleme turu görür. Üçüncü turda ajan kapsamı küçültür.
11. Tek bir durdurma bayrağı bütün işleri durdurur.
12. Ajan soru sormaz. Ajan en güvenli seçeneği seçer ve kararını PR'a yazar. Ajan gerçek engelde durur ve engeli bildirir.

## Ekipler ve hesaplar

Dört ekip vardır. Tören rolleri ajan olmaz. Sprint, engel ve akış kuralını kontrol servisi yürütür.

| Ekip | Lider | Geliştiriciler |
| --- | --- | --- |
| A | Claude | Claude, Codex |
| B | Claude | Claude, Antigravity |
| C | Claude | Claude, Antigravity |
| D | Claude | Lider kendisi geliştirir |

- Bu dağılım 7 Claude, 1 Codex ve 2 Antigravity hesabı kullanır.
- İkinci Codex hesabı ProPR'ın incelemesine ayrılır. Yazan ve inceleyen model ailesi böylece ayrı olur.
- Proje sahibinin yasakladığı hesap havuza girmez.
- Her hesaba proje sahibi sunucuda bir kez giriş yapar. Ajan parola girmez.
- Bir hesap düşerse havuz o hesabı kapatır ve iş başka hesapla sürer.

## Rapor

- Sprint ve iş yükü grafiklerini Plane verir.
- Akış, engel ve bağımlılık görünümünü `safeboard` verir.
- Pano her olayda güncellenir. Bu yüzden ayrı bir standup toplantısı gerekmez.
- Üç saatte bir gönderilen zamanlı rapor bir zamanlayıcı ister. Proje sahibi zamanlayıcıyı açıkça isterse kurulur.

## Sıra

Her adım küçük bir PR'dır. Bir adım denenmeden sonraki adım başlamaz.

1. İskelet, kurulum aracı ve CI.
2. Kabul kuralları: sohbet, bütçe, derinlik, iş sınırı ve durdurma.
3. Plane yığını ayrı sunucuda ve iki ayrı anahtar: okuyan ve yazan.
4. Ajan çalıştırıcı: önce tek hesap ve tek iş.
5. ProPR'ın sunucuya taşınması ve `auto-merge` etiketinin denenmesi.
6. Raven ve sohbet kapısı.
7. `safeboard` için Plane okuyucusu.
8. Öteki ekipler. Her ekipten önce ölçüler okunur.

## Doğrulanmayanlar

- Plane'in kullanım altındaki belleği ölçülmedi. Boşta ölçülen değer yaklaşık 1,3 GB'tır.
- Raven'ın lisansı ve bot arayüzü bu notta doğrulanmadı.
- ProPR'ın masaüstü uygulaması olmadan Linux'ta kurulumu denenmedi.
- ProPR'ın başka ajanın yazdığı PR'ı `auto-merge` etiketiyle birleştirdiği görülmedi.
- Hesap oturumlarının sunucuda ne kadar açık kaldığı ölçülmedi.
- Sağlayıcıların çok hesaplı kullanım koşulları doğrulanmadı. Bu konu proje sahibinin kararıdır.
- Plane'in kurulacağı ayrı sunucu henüz yok.
