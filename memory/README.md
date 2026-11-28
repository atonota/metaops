# Bellek servisi

Paperclip ajanlarının ortak kalıcı belleğidir. Servis mcp-memory-service 13.1.0 sürümünü kullanır. Lisansı Apache 2.0'dır.

## Dosyalar

- `run.sh`: Servisi başlatır. macOS'ta ve Linux konteynerinde aynı çalışır.
- `memory.env.example`: Gizli olmayan ayarlardır.
- `memory.secret.env`: Bağlantı anahtarıdır. Bu dosya depoya girmez.
- `Dockerfile` ve `compose.yaml`: Hetzner kurulumu içindir.
- `macos-launchd.plist.ornek`: Mac'teki sürekli çalışan servis tanımıdır.

## Mac'te çalışma

- Kurulum `uv tool install "mcp-memory-service==13.1.0" --python 3.12 --with "onnxruntime==1.23.2" --with "tokenizers==0.22.2" --with huggingface-hub` komutuyla yapılır.
- Veri `~/.local/share/metamemory/` klasöründedir.
- Servis yalnız `127.0.0.1:8766` adresinden erişilir.

## Hetzner'e taşıma

1. Sunucuda `memory.secret.env` dosyasını oluşturun. Anahtarı Mac'teki dosyadan güvenli yolla taşıyın.
2. Mac'teki `sqlite_vec.db` dosyasını `memory-data` birimine kopyalayın.
3. `docker compose up -d` komutunu çalıştırın.
4. Ajanların bellek adresini yeni adrese çevirin.

Port dışarıya açılmaz. Erişim yalnız sunucunun içinden veya Tailscale üzerinden olur.
