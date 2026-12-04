# Havuz ayarı kuralı

Bu kural Claude hesap havuzunun nasıl ayarlanacağını anlatır.
Kural hangi hesabın yedek olduğunu söyler.
Kural hangi hesabın ne zaman açılacağını da söyler.

Kuralın sahibi Team SAFe RTE ajanıdır.
Bu kararı Team SAFe Business Owner ajanı verdi.
Kaynak işler AJA-4265 ve AJA-4269 kayıtlarıdır.
Hesap sınırının tasarımı AJA-4267 işindedir.

## Hesaplar

Havuzda altı Claude hesabı vardır. Adları `01`, `02`, `03`, `04`, `05` ve `06` şeklindedir.
Ajanların ortamında hesap sırası `CLAUDE_HAVUZ_HESAPLAR="06 02 03 04 05 01"` olarak durur.

| Hesap | Görevi | Ne zaman açılır? |
| --- | --- | --- |
| `01` | Proje sahibinin hesabı | Yalnız proje sahibinin kararıyla açılır. |
| `02`, `04`, `05`, `06` | Ana hesaplar | Kota yenilenince havuz kendiliğinden açar. |
| `03` | Yedek hesap | Ana hesapların hepsi dolunca açılır. |

## 01 hesabı: proje sahibinin hesabı

1. Hiçbir ajan 01 hesabını açmaz.
2. Hiçbir ajan `CLAUDE_HAVUZ_01` değişkenini yazmaz.
3. Hiçbir ajan `01.dolu` dosyasını silmez ve kısaltmaz.
4. Hiçbir ajan `sinirlar.json` dosyasındaki `acik_son` alanını kendi kararıyla değiştirmez.
5. Hesap yalnız proje sahibinin kararıyla açılır.
   Karar `acik_son` alanını değiştiren bir PR ile depoya girer.
6. Hesap açıkken haftalık kota `haftalik_sinir` değerine gelince hesap ajanlara kapanır.
   Bu değer `sinirlar.json` dosyasındaki `hesaplar.01.haftalik_sinir` alanından gelir.
   Bugünkü değer yüzde 30'dur.
7. Hesabı kapatmak her zaman serbesttir. Örneğin nöbet komutu hesabı kapatabilir.
8. Proje sahibinin kendi Codex hesabı da ajanlara kapalıdır. Codex işleri yalnız Codex 02 hesabıyla yapılır.

## 03 hesabı: yedek hesap

03 hesabının 5 saatlik bir penceresi vardır. Bu pencere birkaç dakikada dolabilir.
Bu yüzden 03 hesabı normal dönüşte kullanılmaz.

1. Normal dönüşte 03 hesabı için iki işaret dosyası durur.
   Dosyalar `03-claude-fable-5-2.dolu` ve `03-claude-opus-5-5.dolu` dosyalarıdır.
2. Ana hesapların hepsi dolunca bu iki işaret silinir. 03 hesabı o zaman açılır.
3. 01 hesabı kapanınca da bu iki işaret silinir. 03 hesabı o zaman son yedek olur.
4. Ana hesaplardan biri açılınca iki işaret yeniden yazılır.
5. İşaretleri yalnız nöbet komutu ve havuz betiği değiştirir. Ajanlar işaretlere elle dokunmaz.

## Ana hesaplar: 02, 04, 05 ve 06

1. Hesap dolunca havuz `NN.dolu` dosyasını yazar. `NN` hesabın adıdır.
2. Dosyadaki saat kotanın yenilenme saatidir.
3. Saat geçince havuz hesabı kendiliğinden yeniden seçer.
4. Hiçbir ajan bu dosyaları erken silmez.

## Bütün hesaplar dolarsa

1. Nöbet komutu ya da havuz proje sahibine tek bir soru kartı açar.
2. Kart hangi hesabın ne zaman açılacağını yazar.
3. 01 hesabını açma kararını yalnız proje sahibi verir.
4. Aynı dolu dönem için ikinci kart açılmaz.

## Ayar nasıl değişir?

1. `sinirlar.json` ve `roller.json` dosyaları yalnız PR ile değişir.
2. PR'ı RTE ya da bir takım açar. Önce QA dener, sonra Committer inceler.
3. PR birleşince canlı kopyayı Team SAFe RM kurar.
   Kurulum `kurulum/canli-kurulum-kurali.md` dosyasındaki adımlarla yapılır.
4. Ajanların `CLAUDE_HAVUZ_HESAPLAR` ayarını yalnız RTE değiştirir.
   RTE değişikliği ve nedenini bir göreve yazar.
5. Havuzun `durum` klasörüne elle dosya yazılmaz. Yalnız nöbet komutu ve havuz betiği yazar.

## Yasaklar

- Hesap adresleri ve kişisel bilgiler bu depoya yazılmaz.
- Token, şifre ve hesap anahtarı bu depoya yazılmaz.
- Hesap açmak için zamanlanmış iş kurulmaz. Cron, launchd ve zamanlı uyanma kullanılmaz.
