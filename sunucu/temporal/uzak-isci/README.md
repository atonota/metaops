# Kuyruk işçileri b3d sunucusunda

Bu klasör, kuyruk işçilerini Mac yerine b3d sunucusunda çalıştırır. İşçi, sıradan görev alıp ajanı başlatan programdır.

## Kapalı alan

- İşçiler ayrı bir kapsayıcıda, yetkisiz bir kullanıcıyla çalışır.
- Kapsayıcı ProPR, Plane ve müşteri dosyalarını göremez. Docker'a da erişemez.
- Kapsayıcının ağ erişimi ayrıca kısıtlanmadı. Sunucunun ulaştığı adreslere o da ulaşabilir.
- Veriler `/srv/kuyruk-isci` klasöründedir. Kod `/opt/mo-kuyruk-isci` klasöründedir.

## Kurallar

- Mac'teki giriş dosyalarını sunucuya kopyalamayın.
- Yasak hesabı burada açmayın. `agy-gemini-2` bu hesaptır, bu yüzden sunucuda kullanılmaz. Giriş betiği yasak adresi `YASAK_HESAP` ortam değişkeninden okur.
- Aynı kuyruğun işçisini iki yerde birden çalıştırmayın.
- Codex kendi kapalı kutusunu kurar. Bunun için işçilere `codex-seccomp.json` kuralı verildi.
- Bu kural, Docker 29.8.2 varsayılanına yalnız beş izin ekler: `clone`, `unshare`, `mount`, `umount2` ve `pivot_root`.
- Proje sahibi bu izni 28 Aralık 2026 Pazartesi günü verdi. Başka izin eklemeden önce yeniden sorun.

## İşin sırası

- İşçi, “BAŞLAMA ŞARTI” satırındaki işlerin PR'ı birleşmeden o işi almaz. İş sırada bekler.
- Plane'deki “Done” yalnız PR'ın açıldığını gösterir. İşçi bu yüzden GitHub'a bakar.
- corecore işçileri, “Referans” satırındaki dosyası açık bir işte olan işi de bekletir.
- Karar bekleyen işi sıraya koymayın. İşçi, karar metnini anlamaz.

## Dokuz Corecore kuyruğu

Her Temporal sunucusu dokuz kodlama işi ve beş ön test çalıştırabilir.
Hesaplar bu yerleri paylaşır. Testler ayrı bir kuyrukta çalışır.
Ön test dosya biçimini, Python sözdizimini ve çakışma izlerini denetler.
Sonucu iş akışının `sonuclar` alanında `ek_test` gösterir.
Ön test, birleştirme kararını vermez. Ürün testleri ve ProPR denetimleri sürer.

1. Önce dokuz sunucunun da hazır olduğunu doğrulayın.
2. Çalışan işleri kesmeden eski işçilerin boşalmasını bekleyin.
3. Dokuz işçiye farklı paylar verin. Dokuzuncu pay `0/9` olur.
4. Yeni akışın girdisine `"ekip": true` ekleyin.
5. Mevcut Corecore akışına `ekip_kur` sinyali gönderin.
6. `durum` sorgusunda `kapasite=9` ve `test_kapasitesi=5` değerlerini doğrulayın.
7. Yalnız bakım için duraklattığınız kuyrukları açın.

İşçi, `TQ_TEK_GOREV=1` ayarında yeni alt görev açmaz.
Ajan adımları aynı görevde yürütür. Dosyayı değiştiren iki iş birbirini bekler.
Kılavuzu yalnız okuyan işler aynı anda ilerleyebilir.
İşçiler aynı taramada tek listeyi paylaşır. Her işçi görevi almadan önce kaydı yeniden doğrular.
Boş bellek 16 GiB veya boş disk 40 GiB altına düşerse yeni işler bekler.

Sunucuda ayrı kurulan izleyici ve besleyici için fark `dokuz-servis.patch` dosyasındadır.
Hüseyin Cengiz geçişten önce hizmet klasöründe dosyaların uyumunu doğrular.
Besleyici her çalışmada en fazla 12 mevcut görevi sıraya alır.
Elle bekletilen işler ve ön koşullar korunur.

```sh
git apply --check uzak-isci/dokuz-servis.patch
python3 -B -m unittest discover -s besleyici -p 'test_besle.py'
```

İşçi testlerini `sunucu/temporal` klasöründe çalıştırın.

```sh
python3 -IB -m unittest discover -s tests -p 'test*.py'
docker compose config --quiet
docker compose -f uzak-isci/compose.yaml --profile isci config --quiet
```

## Hesap girişi

```bash
ssh -t b3d docker exec -it -e YASAK_HESAP=<yasak adres> mo-kuyruk-isci-giris-1 /opt/isci/uzak-isci/giris.sh
```

Açık olan hesap atlanır. Yanlış hesapla girilirse betik o girişi kapatır.

## Geçiş

1. Kuyruğu duraklatın ve çalışan görevlerin bitmesini bekleyin.
2. Mac'teki dört işçiyi kapatın.
3. Kuyruktan sunucuda girişi olmayan hesapları `hesap-cikar` ile çıkarın.
4. Sunucuda `docker compose --profile isci up -d` komutunu çalıştırın.
5. Kuyruğu `bakim_sonrasi_devam` sinyaliyle açın.

Geri dönmek için sunucudaki işçileri kapatın, sonra Mac'teki işçileri açın.
