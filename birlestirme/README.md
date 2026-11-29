# Birleştirme kuralları ve karar betiği

Bu klasör commit, PR, birleştirme, CI ve CD kurallarını tutar. Kullanıcı kuralları 29 Kasım 2026 Pazar günü onayladı.

## Dosyalar

- `kurallar.json` dosyası kuralların asıl kaynağıdır. Betik ayarlarını bu dosyadan okur.
- `kurallar.md` dosyası aynı kuralların okunur biçimidir.
- `pr_karar.py` dosyası karar betiğidir.
- `tests/test_pr_karar.py` dosyası betiğin testlerini içerir.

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

## ProPR erişimi

`kurallar.json` dosyasındaki `propr_merge_access` ayarı bugün `pending` değerindedir. Bu değerde betik birleştirme için `gh` komutunu yazar. ProPR'ın birleştirme erişimi bağlanınca ayar `ready` olur. O zaman betik ProPR yolunu yazar.

## Testler

```bash
python3 -I -m unittest discover -s birlestirme/tests
```
