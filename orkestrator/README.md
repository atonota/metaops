# Orkestratör araçları

Bu klasördeki betikler Paperclip'i izler ve yönetir. Betikler macOS'ta ve Linux'ta aynı çalışır.

## Ortam değişkenleri

| Değişken | Anlamı | Varsayılan |
| --- | --- | --- |
| `PAPERCLIP_API` | Paperclip API adresi | `http://127.0.0.1:3100/api` |
| `PAPERCLIP_COMPANY` | Paperclip şirket kimliği | Bu kurulumun kimliği |
| `ORKESTRATOR_EKRAN` | İzleme ekran dosyalarının klasörü | `~/.local/share/orkestrator/ekran` |
| `AGENTS_JSON` | Ajan ayarlarının yedek dosyası | Betiğin yanındaki `agents.json` |

## Betikler

- `izle2.py`: Paperclip işlerini izler. En çok 60 dakika bekler.
- `pr_birlestir.sh`: frappesetup PR'larını yerelde birleştirir. Bu yol yalnız müşterinin istisna kararıyla kullanılır.
- `claude_geri_al.py` ve `claude_fable_gec.py`: Ajanların model ayarını değiştirir.
- `ozet_ac.py` ve `ultrafix_hatirlat.py`: Tek seferlik işlerdir. Mac'te launchd çalıştırır.

`agents.json` dosyası depoya girmez. Bu dosya ajan ayarlarının yedeğidir.
