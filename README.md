# metaops

Bu depo, Paperclip ve ProPR çalışma ortamının taşınabilir araçlarını içerir. Hedef, ortamı ileride bir Linux sunucusuna Docker ile taşımaktır.

## Klasörler

- `memory/`: Ajanların ortak belleği. mcp-memory-service 13.1.0 sürümünü çalıştırır. Dockerfile ve compose dosyası buradadır.
- `claude-havuz/`: Paperclip ajanlarını Claude hesaplarına dağıtan havuz programı ve testleri.
- `claude-havuz/sinirlar.json`: Havuzun L-2, L-3 ve L-4 sınırları. Dosyada sürüm numarası vardır. Kurallar şimdilik yalnız kayıt yazar. Betik hiçbir çalışmayı bekletmez ve durdurmaz. Kayıtlar `durum/sinir-kayit.jsonl` dosyasına düşer.
- `orkestrator/`: Paperclip'i izleyen ve yöneten yardımcı betikler.

## Kurallar

- Gizli bilgi bu depoya girmez. Anahtarlar `*.secret.env` dosyalarında durur. Bu dosyalar `.gitignore` ile dışarıda tutulur.
- Bütün yollar ortam değişkeniyle verilir. Betikler macOS'ta ve Linux'ta aynı çalışır.

## Testler

Havuz programının testlerini çalıştırmak için:

```bash
cd claude-havuz && python3 -m unittest discover -s tests
```

## Lisans

MIT. Ayrıntı `LICENSE` dosyasındadır.
