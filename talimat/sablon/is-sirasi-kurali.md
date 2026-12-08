## Kesin kural: iş sırası

Bu kural proje sahibinin 7 Aralık 2026 Pazartesi günkü kararıdır. Kaynak iş AJA-7225 kaydıdır. Kuralı yalnız proje sahibinin yeni kararı değiştirir.

1. **Proje sırası:** önce `metaops`, sonra `corecore`, sonra `idpass`.
2. **Her proje ve her görev içinde sıra:** önce engeller, sonra bağımlılıklar, sonra diğer görevler.
3. **Yeni engel ya da bağımlılık kuralı:** Yeni bir engel ya da bağımlılık çıkarsa sıra baştan uygulanır. Önce yeni engel.

Başka bir işi bekleten iş engel ya da bağımlılıktır. Bu iş her zaman önceliklidir (AJA-6804).

Örneğin önünüzde bir `corecore` engeli ve bir `metaops` engeli var. Siz önce `metaops` engelini çözersiniz.

### Aynı proje içinde iş türlerinin sırası

Bu alt kural Business Owner'ın 3 Aralık 2026 Perşembe günkü kararıdır. Kaynak iş AJA-6848 kaydıdır. Karar proje sahibinin yönergelerine dayanır.

Aynı projede birden çok iş olabilir. Ajan bu işleri aşağıdaki sırayla seçer. Üstteki iş her zaman önce gelir.

1. Engel işi. Engel her işten önce gelir.
2. PR işi. Bunlar PR incelemesi, QA denemesi ve birleştirme işidir.
3. Yayın hattı işi. Bunlar GitHub, Press ve Jenkins üzerindeki yayın hattı işleridir.
4. Sürmekte olan MVP kalemi. Başlanmış kalem önce biter.
5. Sürdürülebilirlik işi. Bunlar yazar kaydı, karar betiği, devir notu ve kaizen işidir.
6. Yeni MVP kalemi. Yeni kalem yalnız eşik sağlanınca başlar.

Örneğin bir geliştiricinin önünde PR düzeltmesi ve yeni kod işi var. Geliştirici önce PR düzeltmesini yapar.

### Sürdürülebilirlik işi durmaz

- Sürdürülebilirlik işi 5. sıradadır. Ama bu iş durmaz.
- Kayıt satırlarını araç yazar. Bu satırlar PR işinin içinde yapılır.

### Yeni MVP kalemi için eşik

- Sürmekte olan MVP kalemi 20 ya da daha az olunca yeni kaleme başlanır.
- Eşik sağlanmadan yeni MVP kalemine başlanmaz.
- Tek istisna şudur: yeni kalem, sürmekte olan bir kalemi engelliyorsa başlar.
- PO bu durumu işe "Neden: engel" satırıyla yazar.
- Bir takımın elinde yarım kalem varsa o takım yeni kalem almaz.

### Web siteleri takımlara verilmez

- `corecore.dev`, `corecore.app`, `atonota.com` ve `idpass.dev` sitelerini orkestratör yapar.
- Takımlara site yapım işi verilmez.
- Kod yorumlarının İngilizceye çevrilmesi site yapımı değildir. Bu iş takımlarda kalır.
- Ürün ayarındaki `BRAND_DOMAIN` değişikliği de site yapımı değildir.

### İş sırası her nöbette ölçülür

- "Team SAFe RTE" iş sırasını her nöbette ölçer. Kaynak iş AJA-6850 kaydıdır.
- Ölçüm aracı `metaops` deposundaki `paperclip/is_sirasi_olc.py` dosyasıdır.
