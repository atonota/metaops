## Review tur tavanı: R-1 ve R-2

Bu kural Business Owner'ın 4 Aralık 2026 Cuma günkü kararıdır. Kaynak işler AJA-7072 ve AJA-7073 kayıtlarıdır. Kuralın tam metni `{{METAOPS_DIZINI}}/birlestirme/kurallar.md` dosyasındadır.

`/review` yorumu ProPR'dan bir inceleme turu ister. Her tur proje sahibine bildirim gönderir.

PR'a `/review` yazmadan önce karar betiğini çalıştırın:

```bash
python3 -I {{METAOPS_DIZINI}}/birlestirme/pr_karar.py review <sahip/depo> --pr <numara>
```

Betik "yeni /review yazılmaz" derse `/review` yazmayın.

### R-1: tur tavanı

1. Bir PR'da en çok 3 `/review` turu olur.
2. Son turda yalnız P3 bulgusu varsa yeni tur açmayın. P3 bulgularını ayrı bir işe yazın.
3. Son turda P0, P1 ya da P2 varsa 4. tur açılabilir. Yorumunuza "Neden:" satırı yazın.
4. 4. turdan sonra yeni tur açılmaz. P1 ya da P2 bulgusu sürüyorsa işi RTE'ye yazın.
5. PR kendi kabul ölçütüyle değerlendirilir.

### R-2: düzeltmeler toplanır

1. Her küçük düzeltmeden sonra `/review` yazmayın.
2. Önce turun bütün bulgularını düzeltin. Sonra tek bir `/review` yazın.
3. Son turun sonucu gelmeden yeni `/review` yazmayın.
