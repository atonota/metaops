# Birleştirme kuralları ve karar betiği

Bu klasör commit, PR, birleştirme, CI ve CD kurallarını tutar. Kullanıcı kuralları 29 Kasım 2026 Pazar günü onayladı.

## Dosyalar

- `kurallar.json` dosyası kuralların asıl kaynağıdır. Betik ayarlarını bu dosyadan okur.
- `kurallar.md` dosyası aynı kuralların okunur biçimidir.
- `pr_karar.py` dosyası karar betiğidir.
- `tests/test_pr_karar.py` dosyası betiğin testlerini içerir.
- `tests/test_kimlik_denetimi.py` dosyası kimlik denetiminin testlerini içerir.
- `tests/ornekler/` klasöründe bilinen iyi ve bilinen kötü commit örnekleri vardır.

## Betik ne yapar?

Betik her açık PR için tek bir karar verir. Betik yapılacak işi ve işi yapacak rolü yazar. Betik hiçbir durumda "kullanıcıya sor" demez.

Betik yalnız okur. Betik hiçbir PR'ı değiştirmez ve birleştirmez.

## Kullanım

Bir deponun bütün açık PR'ları için:

```bash
python3 -I birlestirme/pr_karar.py metafrappe/backend
```

Tek bir PR için:

```bash
python3 -I birlestirme/pr_karar.py metafrappe/backend --pr 49
```

Betik `gh` aracını kullanır. `gh` aracında oturum açık olmalıdır.

## Kimlik ve mesaj denetimi

Bu denetim K-07 ve K-08 kurallarını GitHub'da sınar. K-07 yasak satırlı commit mesajını bulur. K-08 yanlış yazarı ve yanlış committer'ı bulur.

Ortak iş akışı `.github/workflows/kimlik-denetimi.yml` dosyasıdır. Başka bir depo bu iş akışını `workflow_call` ile çağırır. Çağıran depo metaops commit kodunu iki yere aynı yazar:

```yaml
jobs:
  kimlik-denetimi:
    permissions:
      contents: read
      pull-requests: read
    uses: karacaismail/metaops/.github/workflows/kimlik-denetimi.yml@<tam-commit-kodu>
    with:
      metaops-ref: <aynı-tam-commit-kodu>
```

İş akışı kuralı kendisi yazmaz. İş akışı `pr_karar.py denetim` komutunu çalıştırır. Karar betiği de aynı kodu kullanır.

Kipi `kurallar.json` dosyasındaki `commit_audit_mode` ayarı belirler:

- Kip "rapor" iken denetim ihlali yazar. PR durmaz. Başlangıç değeri budur.
- Kip "durdur" iken denetim ihlalde kırmızı olur.

Denetimi yerelde de çalıştırabilirsiniz:

```bash
gh api repos/<sahip/depo>/pulls/<numara>/commits --paginate > commits.json
python3 -I birlestirme/pr_karar.py denetim --commits commits.json
```

## ProPR erişimi

`kurallar.json` dosyasındaki `propr_merge_access` ayarı bugün `pending` değerindedir. Bu değerde betik birleştirme için `gh` komutunu yazar. ProPR'ın birleştirme erişimi bağlanınca ayar `ready` olur. O zaman betik ProPR yolunu yazar.

## Testler

```bash
python3 -I -m unittest discover -s birlestirme/tests
```
