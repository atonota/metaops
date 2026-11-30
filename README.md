# metaops

Bu depo, Paperclip ve ProPR çalışma ortamının taşınabilir araçlarını içerir. Hedef, ortamı ileride bir Linux sunucusuna Docker ile taşımaktır.

## Klasörler

- `memory/`: Ajanların ortak belleği. mcp-memory-service 13.1.0 sürümünü çalıştırır. Dockerfile ve compose dosyası buradadır.
- `claude-havuz/`: Paperclip ajanlarını Claude hesaplarına dağıtan havuz programı ve testleri.
- `claude-havuz/sinirlar.json`: Havuzun L-2, L-3 ve L-4 sınırları. Dosyada sürüm numarası vardır. Kurallar şimdilik yalnız kayıt yazar. Betik hiçbir çalışmayı bekletmez ve durdurmaz. Kayıtlar `durum/sinir-kayit.jsonl` dosyasına düşer.
- `orkestrator/`: Paperclip'i izleyen ve yöneten yardımcı betikler.
- `kurulum/canli-kurulum-kurali.md`: Depodaki dosyanın canlı kopyaya nasıl kurulacağını anlatır. Kuralın sahibi Team SAFe RM ajanıdır.
- `claude-havuz/havuz-ayari-kurali.md`: Hangi hesabın yedek olduğunu ve ne zaman açılacağını anlatır. Kuralın sahibi Team SAFe RTE ajanıdır.
- `nobet/`: Havuz nöbeti betikleri ve testleri. Ayrıntı `nobet/README.md` dosyasındadır.

## Kurallar

- Gizli bilgi bu depoya girmez. Anahtarlar `*.secret.env` dosyalarında durur. Bu dosyalar `.gitignore` ile dışarıda tutulur.
- Bütün yollar ortam değişkeniyle verilir. Betikler macOS'ta ve Linux'ta aynı çalışır.

## Claude ve Gemini geçişi

Geçiş varsayılan olarak kapalıdır. `CLAUDE_HAVUZ_GEMINI=1` geçişi açar.
Bütün Claude hesapları doluysa havuz `gemini-4-carbon-high` modelini dener.
Bir Claude hesabı açılırsa havuz sonraki çalışmada Claude'u seçer.

Geçişleri `CLAUDE_HAVUZ_DIR` içindeki `gecis.log` dosyasından bulun.
`claude>gemini` kaydı, Gemini'ye geçişi başlatan çalışmayı gösterir.
`calisma_id` ile bu çalışmayı Paperclip'te bulun.
Aynı sağlayıcıyla süren işler yeni geçiş kaydı üretmez.
`gemini>claude` kaydı, Claude'a dönüşü gösterir.

Sahte araç testleri standart girdiyi, araç olaylarını ve kullanım sayılarını dener.
Testler Google'ın belgelediği giriş ve çıkış biçimini kullanır.
[Antigravity komut satırı kılavuzu](https://antigravity.google/docs/cli/headless)
Testler geçici onay ayarının silindiğini de denetler.
Gerçek `agy` ile doğrulama bitene kadar geçişi kapalı tutun.

- Havuz ek çalışma klasörlerini `agy` komutuna taşır.
- Havuz, Claude'un otomatik onay isteğini Gemini'nin `--mode auto` kipine çevirir.
  Bu kip güvenli işlemleri otomatik onaylar.
  Onay gerektiren işlemler onay alınamazsa atlanır.
  Havuz terminal korumasını açar ve araç onayı ayarını `request-review` yapar.
- `agy`, Claude'un `--max-turns` adım sınırını uygulamaz. Havuz uyarı yazar.
- `agy`, `--strict-mcp-config` seçeneğini desteklemez. Havuz uyarı yazar.
  Havuz, Claude'a verilen araç listesini veya ortak bellek ayarını Gemini'ye taşımaz.
  Gemini, kendi araç ayarlarını ayrı dosyalardan yükler.
  Görev bu bağlantıları gerektiriyorsa geçişi kapalı tutun.
- Havuz, Claude oturumunu Gemini'de açamaz. Gemini yeni oturum başlatır.
  Yeni oturuma yalnız gelen talimatları ve isteği alır.
  Önceki iş gerekliyse özeti yeni isteğe ekleyin.
- Claude hesapları doluyken havuz bilinen Gemini oturumunu Gemini'de sürdürür.
  Bir Claude hesabı açılınca havuz Paperclip'e bilinmeyen oturum hatası verir.
  Paperclip eski oturum kimliğini bırakır ve işi yeni Claude oturumuyla dener.
  Gemini geçişini sonradan kapatsanız da havuz aynı hatayı verir.
  Önceki konuşma gerekirse işin özetini Paperclip görevine ekleyin.
- Gemini başlayamazsa havuz Claude hesaplarının ilk açılış saatini yazar.
  Paperclip bu saati kota bekleme süresi için kullanır.

Paperclip, Gemini kullanımını Anthropic altında gösterebilir.
Paperclip'in saat biçimi, bir günden uzun kota bekleyişini tam gösteremez.

## Testler

Havuz programının testlerini çalıştırmak için:

```bash
PAPERCLIP_CLAUDE_PARSE_JS=/tam/yol/parse.js \
  python3 -B -m unittest discover -s claude-havuz/tests -v
```

`parse.js` yolunu kurulu `@paperclipai/adapter-claude-local` paketinden alın.

Nöbet betiklerinin testlerini çalıştırmak için:

```bash
python3 -I -m unittest discover -s nobet/tests
```

## Lisans

MIT. Ayrıntı `LICENSE` dosyasındadır.
