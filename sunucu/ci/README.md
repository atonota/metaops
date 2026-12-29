# Sunucuda test çalıştırma

Corecore için dört, Corecore Web için altı makine ayırdık.
Her sanal makine tek bir GitHub Actions işi alır.
İş bitince sunucu o makinenin yazılabilir diskini siler.
Sonraki makine temiz Ubuntu görüntüsünden açılır.

## Hangi işler sunucuya gider?

Depo sahibi kendi deposunda ana dala değişiklik önerir.
GitHub, `B3D_CI` değeri `1` ise uygun işleri sunucuya gönderir.
Gönderen ve isteği açan hesap `karacaismail` olmalıdır.
Dış katkılar ve ana dal çalışmaları GitHub’da kalır.

- Corecore 15 test işini ve son kontrolü sunucuya gönderir.
- Bu sayıya tema ve giriş ekranı testleri de dahildir.
- Corecore Web derleme ve tarayıcı testlerini sunucuya gönderir.
- Web, b3d üzerinde birim testlerini dört parçaya ayırır.
- Tarayıcı testleri b3d üzerinde 42 parçaya ayrılır.
- Chromium 24 parça, WebKit 18 parça kullanır.
- GitHub kendi makinelerinde 14 parçayı korur.
- GitHub iş sırasını, sonuçları ve zorunlu denetimleri yönetir.

## Güvenlik

GitHub herkese açık depolarda kendi test makinenizi kullanmayı riskli buluyor.
[GitHub’ın güvenlik rehberini okuyun](https://docs.github.com/en/actions/reference/security/secure-use).
Kayıt etiketi bir güvenlik sınırı değildir.
Her makineyi güvenilmeyen kod çalıştıracak şekilde ayırın.

- Konuk yalnızca tek kullanımlık kaydı alır.
- Sunucudaki GitHub yetkisi konuk makineye geçmez.
- Konuk ana makineden klasör veya yönetim bağlantısı almaz.
- Ağ kuralları yalnızca test kullanıcısını kapsar.
- Konuk özel ağa ve ana makineye bağlanamaz.
- Dışarıya web erişimi ve belirlenmiş adreslere DNS sorgusu açıktır.
- Corecore için her makine en fazla üç işlemci ve 6 GiB bellek kullanır.
- Web testlerinde her makine en fazla beş işlemci ve 8 GiB bellek kullanır.
- Sunucu bu sınırların içinde sanal makinenin kendi yüküne de yer ayırır.

Yalıtım için KVM, QEMU, systemd ve nftables birlikte çalışır.
Konuk ile ana makine arasındaki güvenlik sınırı sanal makinedir.
GitHub’daki test yetkilerini salt okunur tutun.
Çalışma dosyalarını veya anahtarları depoya eklemeyin.

## Yeni test görüntüsü

Hüseyin Cengiz önce yeni görüntüyü hazırlayıp ağ sınırlarını doğrular.
Kurulum, geçici bir makinede GitHub bağlantısını, Compose ve BuildKit araçlarını sınar.
Deneme başarısız olursa hazırlanan disk yerinde kalır.
Sorunu düzelttikten sonra denemeyi bu komutla tekrarlayın.

`bash /opt/b3d-ci/probe.sh /var/lib/b3d-ci/prepare-v4/disk.qcow2`

Dört kontrol de geçmeden diski kullanmayın.
`base-v4.qcow2` dosyası Docker, Compose ve Buildx paketlerini içerir.
Docker yalnız ihtiyaç duyulan testin sanal makinesinde açılır.
Önceki görüntüyü kullanan işler bitene kadar o dosyayı koruyun.
Yeni görüntü başarısızsa önceki başlatma betiğine dönün.

## Kurulum

Hüseyin Cengiz kurulumu ve geri dönüşü yürütür.
Sunucu Debian 13 ve systemd 257 kullanıyor.
KVM desteğini ve boş disk alanını kontrol edin.
Her makinenin diski en fazla 30 GiB büyüyebilir.
Kurulum için mevcut `happier-gh` bağlantısı gerekir.
Bağlantı iki depoda test makinesi yönetebilmeli.

Aşağıdaki komutları sunucuda bu klasörde çalıştırın.
İlk kurulumda etkin makine olmamalı.

```bash
set -eu
apt-get install --no-install-recommends qemu-system-x86 qemu-utils cloud-image-utils genisoimage curl gnupg nftables
id -u b3d-ci >/dev/null 2>&1 || useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin b3d-ci
install -d -m 0755 /opt/b3d-ci /var/lib/b3d-ci
install -d -m 0700 /var/lib/b3d-ci/build
install -m 0644 *.py *.sh *.service web.conf /opt/b3d-ci/
install -m 0644 *.service /etc/systemd/system/
for n in 1 2 3 4 5 6; do
    install -D -m 0644 web.conf "/etc/systemd/system/b3d-ci@web-$n.service.d/web.conf"
done
python3 -IB -m unittest discover -s /opt/b3d-ci
systemd-analyze verify /etc/systemd/system/b3d-ci*.service
systemctl daemon-reload
systemctl start b3d-ci-net.service
bash /opt/b3d-ci/build.sh
systemctl enable --now b3d-ci@cc-{1..4}.service b3d-ci@web-{1..6}.service
```

İmaj oluşturma betiği Ubuntu imzasını ve dosya özetlerini denetler.
GitHub çalıştırıcısının sürümü ve özeti betikte sabittir.
Yeni sürüme geçerken önce GitHub’ın yayımladığı özeti doğrulayın.
Çalışan makinelerin temel diskini değiştirmeyin.
Önce yeni yönlendirmeyi kapatın ve etkin işleri tamamlayın.

## Kabul ve geri dönüş

Web makinelerinde eski sınırlara dönmek için işlerin bitmesini bekleyin.
Yalnız bu altı hizmetin `web.conf` dosyasını kaldırın.
`systemctl daemon-reload` komutunu çalıştırın. Yeni makineler ilk sınırlarla açılır.

1. Hizmetleri `systemctl list-units 'b3d-ci@*'` ile kontrol edin.
2. İki depoda çevrimiçi makineleri kontrol edin.
3. Her depoda `B3D_CI` değerini `1` yapın.
4. Yeni bir değişiklik isteğinde test sonuçlarını doğrulayın.
5. Sonraki işte makine kimliğinin değiştiğini doğrulayın.

```bash
for repo in corecore corecore-web; do
    gh api "repos/atonota/$repo/actions/runners" --jq '.runners[] | [.name,.status,.busy] | @tsv'
done
```

Sorun çıkarsa Hüseyin Cengiz iki depoda yönlendirmeyi kapatır.

```bash
for repo in corecore corecore-web; do
    gh variable set B3D_CI --repo "atonota/$repo" --body 0
done
```

Bu ayar yeni çalışmalarda GitHub makinelerini seçer.
Başlamış işler ve sıradaki eski işler yer değiştirmez.
Makine kullanımdaysa işi kesmeyin.
İşler tamamlanınca hizmetleri durdurabilirsiniz.

```bash
systemctl disable --now b3d-ci@cc-{1..4}.service b3d-ci@web-{1..6}.service
```
