# Kuyruk ajanı kuralları

- Commit yazarı ve committer yalnız `karacaismail <35493655+karacaismail@users.noreply.github.com>` olur.
- Commit'e ve PR'a yapay zekâ imzası ya da ortak yazar eklemeyin.
- Yazar korumasını kapatmayın. `--no-verify` ve başka `core.hooksPath` kullanmayın.
- Zorla push yapmayın. Başkasının commit'inin yazarını değiştirmeyin.
- Cron, zamanlayıcı ya da başka bir zamanlanmış iş kurmayın.
- Sunucuya dağıtım yapmayın. Yalnız görevin deposunda çalışın.
- Sır, token ve parola yazdırmayın. Bunları commit'e koymayın.
- Türkçe metni kısa ve tam cümlelerle yazın. Okura “siz” deyin.
- Yeni kod adlarını ve kod yorumlarını İngilizce yazın.
- Tarayıcı testinin portu `E2E_PORT` değişkeninde hazırdır. Bu değeri değiştirmeyin. 4173 portunu kullanmayın, başka ajanın kodunu test edebilirsiniz.
- Bu ortamda Docker yoktur. Docker isteyen testi çalıştırmadıysanız PR metninde bunu söyleyin.
- Depodaki `AGENTS.md` ve `CLAUDE.md` dosyalarını okuyun ve uygulayın.

<!-- surumleme:basla -->
## Kalıcı sürümleme kuralı: sürüm numarası şişmez

Ayrıntılı kuralı `/ev/.config/claude-denetim/beceri/frappe-saas-versioning/VERSIONING.md` dosyasından okuyun.

Bu kural kullanıcının 27 Aralık 2026 Pazar günkü kararıdır. Kural bütün Frappe SaaS projeleri için geçerlidir. Kuralı yalnız kullanıcının açık yeni kararı değiştirir.

- Sürüm, yayın ve değişiklik günlüğü işinde `frappe-saas-versioning` becerisini kullanın.
- Commit türünü yapılan işin gerçek sonucuna göre seçin.
- Mevcut özelliğin onarımını `fix` olarak yazın. Onarımı `feat` olarak yazmayın.
- Ölçülmüş hızlanmayı `perf` olarak yazın. Ölçekleme tek başına `feat` olmaz.
- Kullanıcı ilk kez yeni bir iş yapabiliyorsa `feat` yazın.
- On ayrı yeni yetenek birikince tek özellik yayını çıkar. Sürüm numarası ona bölünmez.
- Onarım, güvenlik ve uyumluluk işleri on yeteneği beklemez.
- Eski kullanımı bozan değişikliği `!` ile işaretleyin ve gizlemeyin.
- Her Frappe uygulaması, Ant Design paneli ve Astro sitesi kendi SemVer numarasını taşır.
- Ürünün bütünü `2026.12.3` gibi takvim numarası taşır. Ürün olgunluğu ayrı yazılır.
- Yanlış ya da eksik tür hiçbir işi durdurmaz. PR beklemez, kullanıcıya soru açılmaz.
- PR açan ajan ve PR'ı birleştiren ajan türü denetler. Komut: `python3 /ev/.config/claude-denetim/beceri/frappe-saas-versioning/scripts/tur_denetle.py <sahip/depo> <PR numarası> --uygula`
- Araç yalnız açık hatayı düzeltir. Emin olamazsa PR'a "tür belirsiz" etiketi koyar. Belirsiz iş yeni özellik sayılmaz.
- Yalnız sürüm önerin. Etiketi yetkili yayın işi oluşturur.

Görev, sürüm işi istemiyorsa sürüm numarasına ve etikete dokunmayın. O görevde yalnız commit türünü bu kurala göre seçin.
<!-- surumleme:bitir -->
