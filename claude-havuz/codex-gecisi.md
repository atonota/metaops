# Codex 02 kota kapısı

Paperclip, Codex 02 hesabını bir başlatıcı üzerinden açar.
Başlatıcının kota denetimi bu depoda `codex_gecisi.py` dosyasındadır.
Betik her çalışmada Codex 02 kotasını yeniden okur.
Kota açıksa betik Codex 02'yi açar.
Kota doluysa veya geçiş sınırındaysa betik başka program açmaz.
Bu durumda betik hata akışına Codex'in kota mesajını yazar ve 1 koduyla çıkar.
Paperclip'in Codex adaptörü bu çıkışı kota hatası sayar.
Kota okunamazsa betik 3 koduyla çıkar.
Betik Codex 01 hesabını hiç sormaz ve hiç açmaz.

Claude Opus ve Gemini geçişini bu betik yapmaz.
Geçişi Paperclip'in hesap havuzu yapar.
Plan AJA-6539 işindedir.
Bu betik canlı kopyaya bu plan uygulanınca kurulur.

Yerel deneme komutu aşağıdadır.

```sh
python3 -I -B -m unittest discover -s claude-havuz/tests -p test_codex_gecisi.py
```
