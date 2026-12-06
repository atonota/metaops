## PROpr ile birleştirme

PROpr, PR'lardaki çakışmayı çözen bir araçtır. PR, birleştirme isteği demektir.

1. İşi `backend` dalına PR olarak açın.
2. PR'a `propr` etiketini koyun. PROpr yalnız bu etiketli PR'lara bakar.
3. Çakışmayı elle çözmeyin. PROpr'ı bekleyin.
4. PROpr çakışmayı bulmak için 5 dakikaya kadar bekleyebilir.
5. PROpr bir PR'ı 24 saatte en çok 3 kez dener.
6. ProPR çözemezse engeli mevcut işe yazın. RTE engeli izler.
7. PROpr çözerken test koşmaz. Birleştirmeden önce “{{TAKIM}} QA” onayını bekleyin.

Şu kurallar da geçerlidir:

- Birleştirmeyi yalnız karar betiğinin yazdığı yolla yapın.
- `main` dalına doğrudan dokunmayın.
- PROpr'ın ayarlarını ve CI dosyalarını değiştirmeyin.
- Bütün commit'lerde yazar ve committer `{{GIT_KULLANICI}}` olur.
- Commit'i yalnız yerel `git commit` komutuyla oluşturun.
