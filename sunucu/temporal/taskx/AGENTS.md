# TaskX ekranı

TaskX görevleri yalnız okur. Ekranı ve sayıları birlikte denetleyin.

- Plane görevini kendi koduyla sayın. Bir görev birden çok kod değişikliği içerebilir.
- Gün sınırını Türkiye saatine göre hesaplayın.
- “Kalan” sayısına önceki günlerin açık görevlerini de katın.
- İptalleri, yeniden açılanları ve aynı gün tekrar biten görevleri sınayın.
- Eksik veriyi sıfır gibi göstermeyin. Son geçerli kaydın zamanını belirtin.
- “Takvim” ilk açılışta ayı gösterir. Bir sayı seçilince ilgili görevler açılır.
- Durumu hem renkle hem yazıyla gösterin. Kullanıcıya kısa Türkçe cümlelerle yol gösterin.
- Renk, boşluk ve boyutları ortak CSS değişkenlerinden alın.
- Önce 320 pikselde deneyin. Ekran genişledikçe yerleşimi uyarlayın.
- Gövde yazısında Outfit kullanın. Gövde en az 16 piksel olsun.
- Diğer yazılar en az 14 piksel olsun.
- Tablolar kendi alanında kayar. Sayfanın tamamı yana taşmamalı.
- Filtrelerde ortak seçim alanını kullanın. Seçimler görünüm değişince korunsun.
- Klavye odağını yalnız Tab veya Shift+Tab başlatsın. İşareti denetimin altında gösterin.
- Yalnız zorunlu renk modunda klavye odağına çevre çizgisi ekleyin.
- Geçişlerde iki yönde de `--gx-hareket` kullanın. Az hareket tercihini koruyun.
- Her görünüm için ayrı kaynak indirmeyin. Gereken kaynakları ağ kaydından doğrulayın.
- Özel ağ adresini, görevleri ve erişim bilgilerini depoya koymayın.

`sunucu/temporal` klasöründe şu kontrolleri çalıştırın.
Tarayıcı denemesi için `TASKX_URL` değişkenine deneme adresini yazın.

```sh
python3 -IB -m unittest discover -s tests -p 'test_taskx*.py'
for motor in chromium firefox webkit
do
    node tests/taskx_tarayici.mjs "$TASKX_URL" "$motor" || exit 1
done
```

Dokunmayı, fareyi ve klavyeyi deneyin. Önceki ekranı yeni ekranla karşılaştırın.
Gerçek cihaz sonuçlarını tarayıcı benzetiminden ayrı kaydedin.
