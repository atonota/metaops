# AJA-7165 yerel ProPR sürümü

Bu paket mevcut AJA-7165 işinin kalıcı kurulum kaynağıdır.
Bu paket, ProPR 0.9.3 için yerel bir düzeltmedir.
Bu paket, üreticinin yayımladığı yeni sürüm değildir.

## Değişen davranış

ProPR birleşme mesajına dal ve model adı eklemez.
Paketli başlatıcı test edilmiş uygulama imajını seçer.
Görev ajanının sabit imajı ve kaynak sürümü korunur.
Dört uygulama servisi aynı ajan ayarlarını alır.

## Kaynak ve lisans

Üst kaynak `https://github.com/integry/propr` deposudur.
Temel paket kaynak sürümü `f9a13635e9d8ffee068e4530ca22f63e965f4087` değeridir.
Kaynak düzeltme commit’i `4559486163a990c59051bd6e864e66a0031da4f9` değeridir.
`packaged-orchestrator.mjs` temel paketten alınmış, değiştirilmemiş kaynak kopyasıdır.
`runtime-mergeConflictHelpers.js` temel imajdan alınmış, değiştirilmemiş kaynak kopyasıdır.
Bu iki dosyanın lisansı Apache 2.0’dır. Metin `LICENSE.propr` dosyasındadır.
Değişiklikler ayrı üretici betiklerde ve fark dosyalarında gösterilir.

## Sabit imaj ve doğrulama

Uygulama imajı şu Docker kimliğiyle sabittir:

```text
sha256:d4838988355ea538258767633d2f13483fd8a50fd672d99eec83b36a454a97a4
```

Bu değer Docker imaj kimliğidir. Kayıt sunucusu manifest özeti değildir.
Görev ajanının imajı temel paketteki sabit değerini korur.
Üretici betikler girdi dosyasının SHA-256 özetini denetler.
Girdi değişmişse üretici betik işlemi reddeder.
Yerel uyum kaydı yalnız bu değişikliği kabul eder.
Bilinmeyen kayıt sürümü ve yanlış alan değeri reddedilir.

## Üretim ve test

Komutları bu klasörde çalıştırın.
Önce özgün girdileri koruyun. Çıktıyı girdi dosyasının üstüne yazmayın.

```sh
node build-apply.mjs
node manifest-patch.mjs manifest-source.json > manifest-local.json
node launcher-patch.mjs packaged-orchestrator.mjs > orchestrator-backport.mjs
node --test manifest-patch.test.mjs launcher-patch.test.mjs
```

Manifest testleri Mac’te kurulu ProPR paketini de okur.
Başlatıcı testleri Docker çağrıları için yalıtılmış bir taklit kullanır.
Bu testler gerçek konteyner kabulünün yerine geçmez.
Gerçek kabulde seçilen imajdan iki ayrı konteyner oluşturulur.
Her konteyner ağsız ve dış klasör bağlanmadan çalışır.
Her konteynerde üç gerçek modül testi geçmelidir.
Yeni konteynerin makine adı kendi kimliğiyle eşleşmelidir.

## Kurulum sınırı

İki üretilen dosya aynı yerel uygulama kopyasına birlikte yerleştirilir.
Eski yerel imzanın kimliği, yetkileri ve bayrakları korunur.
Katı imza doğrulaması geçmeden kopya kurulmaz.
Kurulumdan önce eski uygulama ve imaj yedeklenir.
Üretim ayarlarında üç ajan imajı değeri karşılaştırılır.
Dört serviste bu değerler aynı kalmalıdır.
Yeni imaj mevcut değilse kurulum başlatılmaz.

Bu paket servisleri kendiliğinden yeniden başlatmaz.
Bu paket zamanlanmış iş kurmaz.
Kullanıcı verisi, anahtar ve gerçek ortam dosyası bu depoda bulunmaz.
Yerel imaj arşivi ve geri dönüş paketi uygulama verisinde saklanır.

## Sonraki sürüm

Başka ProPR sürümüne geçişte bu uyum kaydı yeniden kullanılmaz.
Yeni sürüm için kaynak düzeltmesi ve aynı kabul koşulları doğrulanır.
Eski özetleri yeni sürümü kabul ettirmek için değiştirmeyin.
Önce yeni paketi doğrulayın. Sonra sürüm geçişini yapın.
