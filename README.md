# metaops

Bu depo, Paperclip ve ProPR çalışma ortamının taşınabilir araçlarını içerir. Hedef, ortamı ileride bir Linux sunucusuna Docker ile taşımaktır.

## Klasörler

- `memory/`: Ajanların ortak belleği. mcp-memory-service 13.1.0 sürümünü çalıştırır. Dockerfile ve compose dosyası buradadır.
- `claude-havuz/`: Paperclip ajanlarını Claude hesaplarına dağıtan havuz programı ve testleri.
- `orkestrator/`: Paperclip'i izleyen ve yöneten yardımcı betikler.
- `denetim/`: PR farkında test silme ya da test atlatma arayan denetim. Denetim yalnız rapor yazar. Ortak iş akışı `.github/workflows/test-zayiflatma.yml` dosyasıdır.

## Kurallar

- Gizli bilgi bu depoya girmez. Anahtarlar `*.secret.env` dosyalarında durur. Bu dosyalar `.gitignore` ile dışarıda tutulur.
- Bütün yollar ortam değişkeniyle verilir. Betikler macOS'ta ve Linux'ta aynı çalışır.

## Testler

Havuz programının testlerini çalıştırmak için:

```bash
cd claude-havuz && python3 -m unittest discover -s tests
```

Test zayıflatma denetiminin testlerini çalıştırmak için:

```bash
python3 -I -m unittest discover -s denetim/tests
```

## Lisans

MIT. Ayrıntı `LICENSE` dosyasındadır.

<!-- QA denemesi AJA-3273. Bu satır birleştirilmez. -->
