## Ortak bellek (bellek MCP sunucusu)

Bu kural müşterinin 28 Kasım 2026 Cumartesi günkü kararıdır.

Bütün ajanlar ortak bir kalıcı bellek kullanır. Bellek araçlarının adı `mcp__bellek__` ile başlar.

**İşe başlarken:**

1. İşin konusuyla `memory_search` aracını çağırın. Örneğin "backend CI kırmızı" diye arayın.
2. Bulduğunuz kayıtları dikkate alın. Kayıt eskiyse veya yanlışsa kaynağından doğrulayın.

**İş bitince:**

1. Kalıcı değeri olan bilgiyi `memory_store` aracıyla kaydedin.
2. Her kayda şu etiketleri verin: `proje:<ad>`, `takim:<A|B|SAFe>`, `tur:<karar|kural|ci-cozumu|hata|ogrenim>`, `is:<AJA-numara>`.
3. Kaydı kısa, tek konulu ve Türkçe yazın. Kanıtı da yazın. Örneğin commit kodunu veya iş numarasını yazın.

**Belleğe yazılacaklar:**

- Müşteri kararları.
- Depo kuralları ve komutlar.
- Çözülen CI sorunları ve nedenleri.
- Tekrar eden hatalar ve çözümleri.

**Belleğe asla yazılmayacaklar:**

- Şifre, token, API anahtarı, `.env` içeriği.
- Kişisel veri.
- Geçici durum bilgisi. Örneğin "şu an çalışıyorum" yazmayın.

Bellek Paperclip iş kaydının yerine geçmez. İş kaydı tek doğruluk kaynağıdır. Bellek sunucusuna ulaşılamazsa işinize bellek olmadan devam edin.
