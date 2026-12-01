# Klasör kancası

Bu kanca ajanların iki klasörü doldurmasını önler.

- Birinci klasör ev klasörüdür: `/Users/w6x`
- İkinci klasör Belgeler klasörüdür: `/Users/w6x/Documents`

Kanca bu iki klasörün köküne yeni öğe açmayı durdurur. Öğe dosya ya da klasör olabilir.

## Kanca neyi durdurur

- Claude'un `Write` ve `NotebookEdit` araçlarıyla kökte yeni dosya açmasını durdurur.
- Kabuk komutlarını da denetler: `mkdir`, `touch`, `tee`, `cp`, `mv`, `ln`, `install` ve `rsync`.
- Yönlendirmeyi de denetler: `>`, `>>`, `&>` ve `2>`.
- `cd` komutundan sonraki göreli yolu da doğru klasöre bağlar.
- Codex'in `apply_patch` aracında `*** Add File:` ve `*** Move to:` satırlarını denetler.

## Kanca neyi durdurmaz

- Alt klasöre yazmayı durdurmaz. Örneğin `/Users/w6x/Developer/ajan-calisma/deneme/deneme.log` yazılır.
- Var olan dosyayı düzenlemeyi durdurmaz. Örneğin `/Users/w6x/AGENTS.md` düzenlenir.
- Okuma komutlarını durdurmaz. Örneğin `ls` ve `cat` çalışır.

Kanca durdurduğu işte nedeni Türkçe yazar. Mesaj doğru klasörü gösterir: `/Users/w6x/Developer/ajan-calisma/<iş-numarası>`.

## Bilinen sınırlar

- Kanca girdiyi anlayamazsa aracı durdurmaz. Bozuk bir kanca bütün ajanları durdurmasın diye bu seçildi.
- Kanca bir programın kendi içinde açtığı dosyayı göremez. Örneğin `python3 betik.py` komutunun yazdığı dosya denetlenmez.
- Kanca bilinmeyen kabuk değişkenini açamaz. Örneğin `$KLASOR/x.log` yolu denetlenmez. `~`, `$HOME` ve `${HOME}` açılır.
- Bu açıkları denetim betiği yakalar. Denetim betiği ayrı bir iştir.

## Testler

Testler sahte bir ev klasörü kullanır. Gerçek ev klasörüne hiçbir şey yazılmaz.

```bash
/usr/bin/python3 -I -B -m unittest discover -s klasor-kancasi/tests
```

Sahte ev klasörünü `KLASOR_KANCASI_EV` değişkeni verir. Bu değişken yalnız testler içindir.

## Kurulum

Kancayı kurmadan önce kullanıcıdan onay alın. Kanca bütün hesaplardaki bütün ajanları etkiler.

Örnek ayar parçaları `ornek/` klasöründedir. Parçayı dosyadaki `PreToolUse` listesine ekleyin. Listedeki eski kancaları silmeyin.

| Dosya | Kullanılacak parça |
|---|---|
| Claude `settings.json` | `ornek/claude-settings.json` |
| `~/.codex/hooks.json` | `ornek/codex-hooks.json` |
| `/Users/w6x/.config/claude-denetim/codex-accounts/01/hooks.json` | `ornek/codex-hooks.json` |
| `/Users/w6x/.config/claude-denetim/codex-accounts/02/hooks.json` | `ornek/codex-hooks.json` |

Codex 01 hesabının `hooks.json` dosyası `~/.codex/hooks.json` dosyasına bağlantıdır. Bu yüzden iki dosyadan birini düzenlemek yeterlidir. Bu durum 1 Aralık 2026 Salı günü görüldü.

Codex kancası `~/.codex/config.toml` dosyasında `HOOKS = true` ayarı ister. Codex yeni kancayı ilk açılışta onaya sunabilir.

Ayar parçaları kancayı `/Users/w6x/Documents/metaops/klasor-kancasi/kanca.py` yolundan çalıştırır. Bu yol, dal ana dala girdikten sonra geçerli olur.

Kanca Codex 0.171.0 sürümünün kanca biçimine göre yazıldı. Codex bu sürümde Claude ile aynı `permissionDecision` çıktısını kabul eder.
