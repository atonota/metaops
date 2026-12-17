# Sunucu yığını

Bu klasör ajan hattının sunucu yığınını tutar. Yığın Hetzner sunucusunda Docker Engine ile çalışır.

Bu ilk parça yalnız iskelettir. İskelet iki şeyi kanıtlar:

1. Kurulum aracı bir sürümü kurar ve bozuk sürümden son iyi sürüme döner.
2. Kalıcı iş akışı motoru bu PostgreSQL üstünde çalışır.

Pano, sohbet ve ajan çalıştırıcı sonraki küçük PR'larla gelir.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `compose.yaml` | PostgreSQL ve kontrol servisi |
| `kontrol/` | Kontrol servisinin imajı ve kodu |
| `kontrol/requirements.txt` | Paketlerin sürümü ve özeti. `uv pip compile` üretir |
| `kur.py` | Kurulum aracı. Yalnız standart kitaplığı kullanır |
| `prova.sh` | Kurulumun gerçek kapsayıcılarla provası |
| `sunucu.env.example` | Örnek ortam dosyası. Gerçek parola içermez |
| `tests/` | Kurulum aracının hızlı testleri |

## Denetimler

Komutları deponun kökünde çalıştırın.

1. Hızlı testler Docker istemez:

   ```bash
   python3 -I -B -m unittest discover -s sunucu/tests
   ```

2. Prova Docker ister. Prova commit atmaz ve izlenen dosyayı değiştirmez:

   ```bash
   sh sunucu/prova.sh
   ```

GitHub iki denetimi her PR'da koşar. Denetimlerin adı `sunucu-testleri` ve `sunucu-prova` olur.

## Sunucuya kurulum

Ajanlar sunucuya dağıtım yapmaz (CD-5). Kurulumu DevOps sorumlusu yapar.

1. Depoyu sunucuda bir klasöre alın. İstenen commit'e geçin.
2. `sunucu/sunucu.env.example` dosyasını `sunucu/sunucu.secret.env` adıyla kopyalayın.
3. Kopyadaki iki parolayı aynı güçlü değerle değiştirin. Bu dosya depoya girmez.
4. Kurulum aracını çalıştırın:

   ```bash
   python3 -I sunucu/kur.py
   ```

5. Çıkış kodunu okuyun:

   | Kod | Anlamı | Yapılacak iş |
   | --- | --- | --- |
   | 0 | Yeni sürüm çalışıyor | İş bitti |
   | 1 | Yeni sürüm açılmadı. Son iyi sürüm çalışıyor | Hatayı PR ile düzeltin |
   | 2 | Çalışan iyi bir sürüm yok | Kapsayıcı günlüklerine bakın |

6. Sağlık adresini sunucunun içinden sorun:

   ```bash
   curl -s http://127.0.0.1:8790/health
   ```

   Yanıttaki `surum` değeri kurduğunuz commit olmalıdır.

Araç son iyi sürümü `sunucu/.kurulu-surum` dosyasına yazar. Sonraki kurulum bozulursa araç bu sürüme döner.

## Sınırlar

- Servis portu yalnız `127.0.0.1` adresine bağlıdır. Portu internete açmayın.
- Yığın zamanlanmış iş kurmaz.
- Geri dönüş, önceki sürümün imajı sunucuda durduğu sürece çalışır. Eski imajları silmeden önce buna dikkat edin.
