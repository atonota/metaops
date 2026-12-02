# Codex 02 kota geçişi

Paperclip, Codex 02 hesabını bir başlatıcı üzerinden açar.
Başlatıcının kota seçimi bu depoda `codex_gecisi.py` dosyasındadır.
Betik her çalışmada Codex 02 kotasını yeniden okur.
Kota açıksa betik Codex 02 ile devam eder.
Kota doluysa veya geçiş sınırındaysa betik Opus çalıştırıcısını çağırır.
Kota okunamazsa betik 3 koduyla çıkar.

Opus çalıştırıcısı, Paperclip'in gönderdiği komut satırı seçeneklerini ve iş metnini alır.
Çalıştırıcı, Codex yanıt biçimini ve Paperclip'in çalışma izinlerini korumalıdır.
Bu çalıştırıcı hazır olunca Paperclip bağlantısı ayrı bir ortamda denenebilir.
`--gemini-runner` verilirse betik Claude havuzunun kota çıkışını denetler.
Opus çalıştırıcısı 75 koduyla çıkmalı.
Hata akışında `CLAUDE_HAVUZ_HEPSI_DOLU en_erken=<epoch>` satırı bulunmalı.
Opus çalıştırıcısı yanıt akışına yazdıysa betik Gemini çalıştırıcısını açmaz.
Geçiş olursa Gemini çalıştırıcısı aynı iş metnini ve komut seçeneklerini alır.
Bu seçenek, gerçek Paperclip bağlantısında henüz denenmedi.

Yerel deneme komutu aşağıdadır.

```sh
python3 -B -m unittest discover -s claude-havuz/tests -p test_codex_gecisi.py
```
