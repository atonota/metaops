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
Gemini geçişi için AJA-6248 işinin kota çıkışı gerekir.

Yerel deneme komutu aşağıdadır.

```sh
python3 -B -m unittest discover -s claude-havuz/tests -p test_codex_gecisi.py
```
