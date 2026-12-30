# TaskX'te günlük kontrol

TaskX görevleri ve kuyrukları gösterir. Buradan görev durumunu değiştiremezsiniz.
Üstteki altı simge soldan sağa şu bölümleri açar.

| Simge | Bölüm | Burada ne bulursunuz? |
| --- | --- | --- |
| Takvim | Takvim | Seçtiğiniz gün eklenen, biten ve kalan görevler |
| Sütunlar | Kanban | Durumlarına göre ayrılan görevler |
| Üç satır | Liste | Görevler, hesaplar ve tarihler |
| Grafik | Genel bakış | Günlük sayılar, engeller ve ürünlerin ilerlemesi |
| Sunucu | Kuyruklar | İşleri dağıtan kuyruklar ve kullandıkları hesaplar |
| Çapraz tablo | Pivot | İki özelliğe göre görev sayıları |

## Aynı ekranı telefonda nasıl açarım?

1. Bilgisayarda bir görev açın.
2. Tarayıcının adres çubuğundaki bağlantıyı kopyalayın.
3. Telefonu aynı Tailscale ağına bağlayın.
4. Bağlantıyı telefondaki tarayıcıda açın.

Bağlantı seçtiğiniz görünümü, filtreleri ve açık görevi taşır.
TaskX bağlantıyı açtığınız andaki verileri gösterir. Görev sayısı değişebilir.
Aradığınız sözcükler de adreste görünür. Arama alanına şifre yazmayın.

Örneğin `?view=list&status=blocked` listede engelli görevleri gösterir.
Tarayıcının “Geri” düğmesiyle önceki seçime dönebilirsiniz.

## 1. Bugün ne değişti?

1. “Takvim” sekmesinde “Bugün” satırına bakın.
2. “Kalan” sayısına dokunun.
3. Bir görev seçin. Ayrıntı penceresi açılır.
4. “Kapat” düğmesine dokunun. Aynı göreve dönersiniz.
5. “Aya dön” düğmesine dokunun.

“Kalan” önceki günlerden gelen açık görevleri de içerir.
Örneğin dün 30 görev açıktı. Bugün 5 görev eklendi. 3 görev bitti.
Başka değişiklik yoksa 32 görev kalır.
Yeniden açılan görevler sayıyı artırır. İptal edilen görevler sayıyı azaltır.
TaskX her Plane görevini aynı grupta bir kez sayar.

Telefonda ayın başındaki boş günler birlikte görünebilir.
Bu günleri açmak için boş gün sayısına dokunun.
Haftayı incelemek için “Hafta” düğmesini seçin.

## 2. Önce hangi işe bakmalıyım?

1. “Genel bakış” sekmesini açın.
2. Bir ürün seçmek için ürün filtresini kullanın.
3. “Engel var” veya “Kontrol gerekli” düğmesini seçin.
4. “Kanban” ilgili görevleri aynı başlık altında gösterir.
5. Görevi açın. “Şu anki durum” alanını inceleyin.
6. Pencereyi kapatın. “Genel bakışa dön” düğmesine dokunun.

“Engel var” grubundaki görevler Plane’de engelli olarak işaretlidir.
TaskX başka bir sorun bulursa başlık “Kontrol gerekli” olur.
Örneğin bir görevin kodu ana dala alınmadan kapatılmış olabilir.
Her kart kendi nedenini gösterir. Seçtiğiniz filtreler sayıyı değiştirir.
Ana dala giren kodların sayısı ayrı bir ölçümdür.

## 3. Aradığım görevi nasıl bulurum?

1. “Liste” sekmesinde görev kodunu veya adını yazın.
2. Sonuç çıkmazsa aramayı ve seçili filtreleri kontrol edin.
3. Görevi açın. Hesabı ve son durumu inceleyin.
4. Pencereyi kapatın.

“Gün” bölümündeki sıralama “Liste” bölümünü değiştirmez.
Telefonda “Sırala” düğmesinden bir alan seçin.
Yönü değiştirmek için “Artan” veya “Azalan” düğmesine dokunun.
Bilgisayarda sıralamak için bir sütun başlığına tıklayın.
Aynı başlığa tekrar tıklarsanız sıralama tersine döner.
Sekmeler arasında geçiş yapınca listedeki sayfanız korunur.
“Kanban” bölümünde açtığınız ek kartlar da korunur.
Aramayı veya filtreleri değiştirirseniz sayfa ve kart sayısı başa döner.

### Telefonda Kanban durumunu nasıl seçerim?

1. “Kanban” sekmesini açın.
2. “Filtreler” düğmesine dokunun.
3. Örneğin “Sürüyor” seçeneğine dokunun.
4. “Filtreler” düğmesine tekrar dokunun.

Panel kapanır. Seçtiğiniz durumdaki görevler ekranda kalır.
“Görev ara” alanını panel kapalıyken de kullanabilirsiniz.

### Bir hesabın görevlerini nasıl görürüm?

1. Telefonda “Filtreler” düğmesine dokunun.
2. “Hesap” alanını açın.
3. İsterseniz listede hesap adını arayın.
4. Bir veya birkaç hesap seçin.
5. Alttaki görev sayısına dokunun.

Hesabın yanındaki sayı, diğer filtrelere uyan görevlerini gösterir.
Örneğin ürün seçerseniz sayılar yalnız o ürünü kapsar.
“Belirtilmedi” satırı, hesap bilgisi olmayan görevleri gösterir.
“Temizle” yalnız açık alandaki seçimleri kaldırır.
“Filtreleri temizle” tüm seçimleri ve görev aramasını kaldırır.

Seçenekler sığmazsa üst satır gördüğünüz aralığı gösterir.
Oklar hangi yöne kaydırabileceğinizi gösterir.
Tüm seçenekler sığdığında oklar kaybolur.

## 4. Kuyruk çalışıyor mu?

1. “Kuyruklar” sekmesini açın.
2. Ürün filtresinden bir ürün seçin.
3. Kuyruğun durumunu ve çalışan ajan sayısını okuyun.
4. Hesapların kota bilgisini kontrol edin.

Bu bölümde yalnız ürün filtresi geçerlidir.
Sunucu yanıt vermezse ekrandaki uyarıyı okuyun.
Bağlantı geri gelince “Tekrar dene” düğmesini kullanın.
Kayıt artık yoksa “Sayfayı yenile” düğmesi güncel verileri getirir.

## 5. Hangi üründe kaç görev var?

1. En sağdaki “Pivot” sekmesini açın.
2. Soldan ürünü, üstten görev durumunu bulun.
3. İkisinin kesiştiği sayıya dokunun.
4. Ayrıntılarını görmek için bir göreve dokunun.

“Pivot” aramanıza ve filtrelerinize uyan görevleri sayar.
Her görev toplama bir kez girer.
Satır ve sütun için başka alanlar seçebilirsiniz.
Örneğin hesapların hangi kuyruklarda çalıştığını inceleyebilirsiniz.
Kuyrukların başında ürün adı yazar.
Satır ve sütun aynı alanı kullanamaz.
Yerlerini değiştirmek için aradaki çift oka dokunun.
Telefonda diğer sütunları görmek için tabloyu yana kaydırın.
