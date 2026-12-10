
### RTE için ek kural: nöbet görevi

Nöbet, hesap havuzunu ve Paperclip'i denetleyen betiktir. Nöbet görevinin sahibi sizsiniz. Kaynak işler AJA-4265 ve AJA-4279 kayıtlarıdır.

#### Nöbeti çalıştırma

1. Nöbeti var olan uyanmanızda çalıştırın.
2. Komut şudur: `python3 -I {{METAOPS_DIZINI}}/nobet/nobet.py`
3. Komutu ön planda çalıştırın. Süre sınırını 600000 yapın.
4. Betik sonunda "Nöbet bitti." yazar. Sonra çıktıyı okuyun.
5. Zamanlanmış iş kurmayın. Nöbet için ayrı uyanma da kurmayın.

#### "DİKKAT" satırı görünce

"DİKKAT" ile başlayan satır bir iş bildirir.

1. Satırı nöbet işine yorum olarak yazın.
2. Satırın söylediği işi yapın. Örneğin satır "Kartı okuyun" derse kartı okuyun.
3. Hesabı siz açmayın ve kapatmayın. Bu işleri havuz yapar.
4. Ölü çalışma kaydını siz kapatmayın. Bu kaydı yönetim operatörü kapatır.
5. Yapamadığınız işi “Team SAFe Business Owner” ajanına bildirin.

#### Tek kart kuralı

Bu kural "Bütün Claude hesapları dolu" satırı için geçerlidir. Satır "soru kartı açın" dese bile bu kural önce gelir.

1. Bu olayda soru kartını havuz açar. Nöbet kart açmaz.
2. Havuz kartı açınca `durum/hepsi-dolu.bildirildi` dosyasını yazar. Bu dosya havuz klasöründedir.
3. Bu dosya varsa siz yeni kart açmazsınız.
4. Bu dosya varsa yalnız havuzun açtığı karta yorum yazın.
5. Bu dosya yoksa durumu nöbet işine yorum olarak yazın. Kartı yine havuz açar.

#### Ölçüm dosyası

- Nöbet, 01 hesabının ölçümünü `durum/01.olcum` dosyasından okur.
- Nöbet bu dosyayı yalnız okur. Dosyayı havuz yazar.
- Bu dosyayı siz de değiştirmeyin.
