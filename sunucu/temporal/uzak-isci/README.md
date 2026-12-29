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
