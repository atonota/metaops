## Review tur tavanı: R-1 ve R-2

Ajanlar PR'a `/review` yorumu yazmaz.
Geliştirici aynı turun bulgularını birlikte düzeltir.
Aynı commit için yeniden inceleme başlatmayın.
Aynı engel sürüyorsa mevcut kaydı kullanın.

Geçmiş turları görmek için şu komutu çalıştırın:

```bash
python3 -I {{METAOPS_DIZINI}}/birlestirme/pr_karar.py review <sahip/depo> --pr <numara>
```

Betik yalnız izinli ekip hesaplarının yorumlarını sayar.
Son turun yanıtını yalnız izinli ProPR hesabından okur.
Üçüncü turda yalnız P3 bulgusu kalırsa geliştirici bu bulguları ayrı işe yazar.
Dördüncü turda ciddi bulgu sürerse Team SAFe RTE engeli inceler.
