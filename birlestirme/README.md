# Birleştirme kuralları ve karar betiği

Bu klasör commit, PR, birleştirme, CI ve CD kurallarını tutar. Kullanıcı kuralları 29 Kasım 2026 Pazar günü onayladı.

## Dosyalar

- `kurallar.json` dosyası kuralların asıl kaynağıdır. Betik ayarlarını bu dosyadan okur.
- `kurallar.md` dosyası aynı kuralların okunur biçimidir.
- `pr_karar.py` dosyası karar betiğidir.
- `tests/test_pr_karar.py` dosyası betiğin testlerini içerir.
- `qa_kabul.py` dosyası QA kabulünü commit'e yazan araçtır.
- `tests/test_qa_kabul.py` dosyası aracın testlerini içerir.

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

## QA kabulü: `qa_kabul.py`

QA kabulü bugüne kadar yalnız `auto-merge` etiketiyle görünürdü. Etiket PR'da kalır. Yeni commit gelince de kalır. Bu yüzden QA kabulü ayrıca commit'e yazılır.

Araç `qa/acceptance` adlı commit durumunu yazar. Commit durumu tek bir commit koduna bağlıdır. PR'a yeni commit gelirse yeni commit'te bu durum yoktur. Böylece eski kabul yeni commit'e geçmez.

### QA kabul ettiyse

QA denediği commit kodunu ve kanıt bağlantısını verir.

```bash
python3 -I birlestirme/qa_kabul.py metafrappe/backend --pr 49 --commit <commit-kodu> --sonuc kabul --kanit <https-bağlantısı>
```

Araç `qa/acceptance` durumunu `success` yazar. Kanıt bağlantısı durumun `target_url` alanına yazılır. Kanıt bağlantısı örneğin QA'nın Paperclip yorumu ya da PR yorumu olabilir.

### QA reddettiyse

```bash
python3 -I birlestirme/qa_kabul.py metafrappe/backend --pr 49 --commit <commit-kodu> --sonuc ret --kanit <https-bağlantısı>
```

Araç durumu `failure` yazar.

### Araç ne zaman durum yazmaz?

- Kanıt bağlantısı yoksa araç durum yazmaz. Bağlantı `https://` ile başlamalıdır.
- PR'ın son commit'i QA'nın denediği commit değilse araç durum yazmaz. Araç "PR'a yeni commit geldi" der. Bu durumda QA yeni commit'i yeniden dener.
- Sonuç `kabul` ya da `ret` değilse araç durum yazmaz.

Araç durum yazmazsa çıkış kodu 2 olur ve hata nedeni yazılır.

### Durumu okumak: `--denetle`

```bash
python3 -I birlestirme/qa_kabul.py metafrappe/backend --pr 49 --denetle
```

Bu kip PR'ın son commit'ini bulur. Sonra o commit'teki `qa/acceptance` durumunu yazar. Durum yoksa `qa/acceptance: yok` yazar. Belirli bir commit için `--pr` yerine `--commit <commit-kodu>` verin. `--json` makine için JSON çıktı verir.

Durum `success` ise çıkış kodu 0 olur. Durum yoksa ya da `failure` ise çıkış kodu 1 olur.

### QA talimatına eklenecek satır

"Kabul ettiğiniz PR'da `qa_kabul.py` ile `qa/acceptance` durumunu yazın. Sonra `auto-merge` etiketini koyun."

## Birleştirme kuyruğu gelince

Birleştirme kuyruğu (merge queue) PR'ı geçici bir dalda dener. Geçici dalın commit'i PR'ın son commit'inden farklıdır. Bu yüzden `qa/acceptance` durumu geçici commit'te yoktur.

`qa/acceptance` zorunlu denetim olursa kuyruk bu durumu bekler. Durum geçici commit'e yazılmazsa kuyruk kilitlenir. Bu yüzden kuyruğun CI işi durumu geçici commit'e de yazar.

Kuyruğun CI işi `merge_group` olayında koşar. İş için gereken adım şöyledir:

1. Geçici dalın adından PR numarasını bulun. Dal adı `gh-readonly-queue/main/pr-<numara>-<commit>` biçimindedir.
2. PR'ın son commit'indeki durumu okuyun:
   `python3 -I birlestirme/qa_kabul.py <sahip>/<depo> --pr <numara> --denetle --json`
3. Durum `success` ise durumu geçici commit'e de yazın. Kanıt bağlantısı aynı kalır. Geçici commit `github.sha` değeridir:
   `gh api -X POST repos/<sahip>/<depo>/statuses/${{ github.sha }} -f state=success -f context=qa/acceptance -f target_url=<kanıt>`
4. Durum `success` değilse adım başarısız olur. Kuyruk bu PR'ı birleştirmez.

Bu iş için iş akışına `statuses: write` izni gerekir. İş akışı `.github` klasöründedir. Bu yüzden değişikliği önce SecOps inceler. Adım kuyruk işiyle birlikte eklenir.

## Testler

```bash
python3 -I -m unittest discover -s birlestirme/tests
```
