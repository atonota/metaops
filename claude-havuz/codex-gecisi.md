# Codex 02 kota kapısı ve geçiş

Paperclip, Codex 02 hesabını bir başlatıcı üzerinden açar.
Başlatıcının kota denetimi bu depoda `codex_gecisi.py` dosyasındadır.
Betik her çalışmada Codex 02 kotasını yeniden okur.
Kota açıksa betik Codex 02'yi açar.
Kota okunamazsa betik 3 koduyla çıkar.
Betik Codex 01 hesabını hiç sormaz ve hiç açmaz.

## Codex 02 doluysa ne olur?

Kota doluysa veya geçiş sınırındaysa iş aynı çalışmada sürer.
Bu karar AJA-7317 işinde alındı.

1. Betik aynı klasördeki Claude havuzunu açar. Havuz dosyasının adı `claude` adıdır.
2. Havuz boş bir Claude hesabı seçer ve işi o hesapla yapar.
3. Bütün Claude hesapları doluysa havuz işi Gemini ile yapar.
4. Betik bu geçiş için `CLAUDE_HAVUZ_GEMINI=1` değerini kendisi verir.
5. Claude ve Gemini de doluysa betik hata akışına Codex'in kota mesajını yazar.
6. Bu durumda betik 1 koduyla çıkar. Paperclip'in Codex adaptörü bu çıkışı kota hatası sayar.

## Çeviri köprüsü

Paperclip'in Codex adaptörü yalnız Codex olaylarını okur.
Havuz ise Claude olayları yazar.
`codex_kopru.py` dosyası havuzun çıktısını Codex olaylarına çevirir.
Köprü yalnız üç şeyi çevirir: ajan mesajını, son sonucu ve kullanım sayısını.
Köprü, adaptörün verdiği Codex seçeneklerini de Claude seçeneklerine çevirir.
Köprü tanımadığı bir seçenek görürse havuzu açmaz. Betik o zaman kota mesajıyla çıkar.

## Köprünün bilinen sınırları

- Geçişte yeni oturum açılır. Claude, Codex oturumunun geçmişini görmez.
- Köprü Paperclip'e oturum kimliği vermez. Paperclip eski Codex oturumunu saklar.
- Paperclip harcamayı Codex hesabına yazar. Gerçek harcama Claude ya da Gemini hesabındadır.
- Codex klasöründeki beceriler ve MCP ayarı Claude'a geçmez.
- Codex modeli ve Codex ayar seçenekleri Claude'a geçmez. Modeli havuz seçer.
- Araç çağrıları Paperclip kaydında görünmez. Yalnız ajan mesajları görünür.
- Köprü, adaptörün 2026.1117.0 sürümündeki olay biçimine bağlıdır. Sürüm değişince testleri yeniden koşun.

## Doluluk dosyası

Havuz her hesabın durumunu `durum/doluluk.json` dosyasına yazar.
Başlatıcı `--output` seçeneğiyle açılırsa bu dosyayı da yeniler.
Bu yenileme her Codex 02 açılışında olur. Bu karar AJA-6240 işinde alındı.

1. Başlatıcı Codex 02 kotasını okur.
2. Başlatıcı sonucu `--output` ile verilen dosyaya yazar.
3. Başlatıcı havuzu `--doluluk-yaz` seçeneğiyle açar.
4. Havuz yalnız doluluk dosyasını yazar. Havuz hesap seçmez ve iş açmaz.
5. Yenileme başarısız olursa Codex çalışması yine sürer.

Ayrı bir zamanlayıcı yoktur. Dosyada şifre, token ve e-posta yoktur.

## Kurulum

Bu betik canlı kopyaya henüz kurulmadı.
Kurulum ayrı bir karardır. Plan AJA-6539 işindedir.
Kurulumda üç dosya aynı klasörde durmalıdır: `codex_gecisi.py`, `codex_kopru.py` ve `claude`.

## Yerel deneme

Yerel deneme komutu aşağıdadır.

```sh
python3 -I -B -m unittest discover -s claude-havuz/tests -p 'test_codex_*.py'
```
