## Yerelde hızlı test, tam matris GitHub CI'da

Bu kural 28 Kasım 2026 Cumartesi günü eklendi. Kaynak iş AJA-2153 kaydıdır.

Yerelde yalnız hızlı testleri koşun. Hızlı testler şunlardır:

- birim testleri,
- lint,
- tip denetimi,
- tek bir Playwright projesi ve yalnız 320 px genişlik.

Tam tarayıcı matrisi GitHub CI'da koşar. PR açılınca CI bu matrisi kendisi koşar.

Yerelde tam matrisi yalnız gerekçe yazınca koşun. Gerekçeyi testten önce göreve yorum olarak yazın.

Playwright testi ağır test kilidinden geçer. Aynı anda en çok 2 ajan Playwright koşar. Test bitince açtığınız ortamı kapatın.
