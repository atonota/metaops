# Talimat üreticisi

Bu klasör ajan talimat dosyalarını üretir. Her ajanın tek bir `AGENTS.md` dosyası vardır.

Ortak bölümler tek bir yerde durur. Role özgü bölümler rolün kendi klasöründe durur.

## Klasörler

- `sablon/` klasöründe ortak bölümler durur. Her bölüm bir Markdown dosyasıdır.
- `roller/` klasöründe her ajan için bir JSON dosyası ve bir klasör durur.
- `cikti/` klasörüne betik yazar. Bu klasör depoya girmez.
- `tests/` klasöründe test durur.

## Ortak kesin kurallar

Dört ortak kural her ajanın dosyasının sonunda durur. Kaynak işler AJA-6888 ve AJA-7225 kayıtlarıdır.

- `is-sirasi-kurali.md` iş sırası kuralıdır.
- `talep-yolu-kurali.md` talep yolu kuralıdır.
- `p3-bulgu-kurali.md` P3 bulgu kuralıdır.
- `standart-uyumu-kurali.md` standart uyumu kuralıdır.
- `yeni-is-yasagi-kurali.md` yeni iş yasağı kuralıdır.
- `engel-odagi-kurali.md` engel odağı kuralıdır.

Aynı dosyalar `paperclip/kurallar/` klasöründe de durur. Test iki kopyanın aynı olduğunu denetler.

Canlı dosyalara bu bölümleri `paperclip/kesin_kurallar_ekle.py` betiği ekler.

## Rol dosyası

Rol dosyası JSON biçimindedir. JSON, veriyi yazıyla taşıyan bir biçimdir.

Rol dosyası şu alanları taşır:

- `ad` ajanın Paperclip adıdır. Örneğin "Team A Architect".
- `anahtar` dosya adı olarak kullanılan kısa addır.
- `takim` ajanın takımıdır. Havuz ajanlarında bu alan yoktur.
- `giris` giriş metnini tanımlar.
- `bolumler` bölümlerin sıralı listesidir.

`giris` alanı iki biçimde yazılır:

- `{"bicim": "scrum", "unvan": "...", "yonetici": "..."}` biçimi şablondaki giriş metnini kullanır. `bagli_ajanlar` listesi isteğe bağlıdır.
- `{"dosya": "giris.md"}` biçimi rolün klasöründeki hazır metni kullanır.

`bolumler` listesindeki her öğe şu türlerden biridir:

- `{"ortak": "ekip-duzeni"}` şablondaki ortak bölümü kullanır.
- `{"ortak": "is-devri", "bicim": "po"}` ortak bölümün adı verilen biçimini kullanır.
- `{"ortak": "commit-pr", "ek": "committer"}` ortak metnin sonuna eki koyar.
- `{"rol": "goreviniz"}` rolün klasöründeki Markdown dosyasını kullanır.

## Yalnız RTE'ye giden ekler

İki ek yalnız "Team SAFe RTE" dosyasına girer.

- `commit-pr.ek.rte.md` havuz ayarı kuralıdır.
- `bekleme-kurali.ek.rte.md` nöbet görevi kuralıdır. Kaynak iş AJA-4279 kaydıdır.

Test, nöbet bölümünün başka hiçbir ajanın dosyasında olmadığını denetler.

## Değişkenler

Şablonda değişken `{{AD}}` biçiminde yazılır.

Rol değişkenleri rol dosyasından gelir. Bunlar `AD`, `TAKIM`, `UNVAN` ve `YONETICI` değişkenleridir.

Yerel değişkenler depo dışındaki bir JSON dosyasından gelir. Bunlar `METAOPS_DIZINI`, `GIT_KULLANICI` ve `GIT_EPOSTA` değişkenleridir.

Yerel dosya canlı klasörün yolunu ve ajan kimliklerini de taşır. Depoya yalnız `ornek-yerel.json` girer. Bu dosyada sahte değerler vardır.

Betik doldurulmamış bir değişken bulursa durur. O durumda hiçbir dosya yazılmaz.

## Komutlar

Dosyaları üretmek için:

```bash
python3 -I -B talimat/uret.py --yerel <yerel.json>
```

Fark raporunu da üretmek için:

```bash
python3 -I -B talimat/uret.py --yerel <yerel.json> --fark <rapor.md>
```

Fark raporu her dosya için "aynı" ya da "farklı" yazar. Dosya farklıysa rapor farkı gösterir. Betik canlı dosyayı yalnız okur.

Betik canlı klasöre yazmaz. Çıktı yolu canlı klasörle çakışırsa betik durur.

Testi koşmak için:

```bash
python3 -I -B -m unittest discover -s talimat/tests
```

Test yalnız depodaki dosyalarla çalışır. Test CI'da da koşar.
