# Ajan talimatları

<!-- frappe-saas-versioning:begin -->
## Kalıcı sürümleme kuralı

Sürüm, yayın, etiket ve değişiklik günlüğü için `frappe-saas-versioning` rehberini kullanın.
Projede `VERSIONING.md` varsa önce bu dosyayı okuyun.
Son yayımlanan davranışı test ve belgelerle karşılaştırın.

- Eski davranışı geri getiren onarıma `fix` yazın.
- Ölçüm aynı işin hızlandığını gösteriyorsa `perf` yazın.
- Kullanıcı ilk kez yeni bir iş yapabiliyorsa `feat` yazın.
- Kapasite artışı tek başına yeni özellik sayılmaz.
- Davranış değişmiyorsa iç düzenlemeye `refactor` yazın.
- Yalnız Astro içeriği değiştiyse `content` yazın.
- Eski kullanım bozulursa türe `!` ekleyin. Geçişi ve geri dönüşü açıklayın.
- Kanıt eksikse `incele` yazın. Belirsiz işi yeni özellik saymayın.

On ayrı yetenek birikince tek özellik yayını çıkar.
Aynı yeteneği bütün katmanlarda bir kez sayın.
Erken yayın gerekiyorsa gerekçeyi kaydedin.
Onarım, güvenlik ve uyumluluk işleri bu eşiği beklemez.
Her onarımı değişiklik günlüğünde ayrı gösterin.

Her bağımsız Frappe uygulaması kendi SemVer numarasını taşır.
Ant Design paneli ve Astro sitesi de ayrı numaralanır.
SemVer büyük sürüm, küçük sürüm ve yama numarasından oluşur.
Sürüm önerisinde her bileşene en yüksek etkiyi bir kez uygulayın.
Sürüm numarasını ona bölmeyin.
Ürünün bütünü için yıl, ay ve sıra kullanın.
Ürünün olgunluğunu ayrıca belirtin.

Değişiklik isteğini (PR) açınca başlık türünü denetleyin.
Birleştirmeden önce denetimi yineleyin.
Rehberin kökünde `python3 scripts/tur_denetle.py <sahip/depo> <PR numarası> --uygula` komutunu çalıştırın.
Araç açık hatayı düzeltir. Emin olamazsa “tür belirsiz” etiketi koyar.
Araç hiçbir başlığı `feat` yapmaz.
Tür denetimini zorunlu tutmayın. Hatalı tür birleşmeyi veya kuyruğu durdurmaz.
Yayını hazırlarken belirsiz türleri yeniden inceleyin.
Araç çalışmazsa sonucu teslim notuna yazın.

Ajan yalnız sürüm önerir. Etiketi yetkili yayın işi oluşturur.
Yayımlanmış etiketleri değiştirmeyin.
<!-- frappe-saas-versioning:end -->
