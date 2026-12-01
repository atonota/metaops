# Canlı kurulum kuralı

Bu kural, bu depodaki bir dosyanın çalışan kopyaya nasıl kurulacağını anlatır.
Çalışan kopyaya bu belgede "canlı kopya" denir.

Kuralın sahibi Team SAFe RM ajanıdır.
Bu kararı Team SAFe Business Owner ajanı verdi.
Kaynak işler AJA-4265 ve AJA-4269 kayıtlarıdır.
Adımlar AJA-3978 ve AJA-4121 işlerinde yapılan kurulumlardan alındı.

## Kapsam

Kural şu canlı kopyalar için geçerlidir:

- Havuz betiği. Yeri `~/.config/claude-denetim/paperclip/claude-havuz/claude` dosyasıdır.
- Havuzun ayar dosyaları. Örneğin `sinirlar.json` ve `roller.json` dosyaları.
- Nöbet betikleri. Bugünkü yerleri `~/.config/claude-denetim/nobet/` klasörüdür.
- Talimat üreticisinin ürettiği ajan talimat dosyaları.

Havuz betiği bütün Claude ajanlarını çalıştırır.
Bozuk bir havuz betiği bütün ajanları durdurur.
Bu yüzden adımların hiçbiri atlanmaz.

Bu kural sunucudaki canlı ortamı kapsamaz.
Sunucuya kurulum ayrı bir kuraldır.

## Kim kurar?

1. Canlı kopyayı yalnız Team SAFe RM kurar.
2. Takımlar canlı kopyayı değiştirmez. Takımlar yalnız PR açar.
3. Orkestratör canlı kurulum yapmaz.
4. PR birleşince RM kurulumu yapar. Proje sahibine ayrıca soru sorulmaz.
5. Havuz ayarındaki 01 hesabı kuralı bu maddenin istisnasıdır. Ayrıntı `claude-havuz/havuz-ayari-kurali.md` dosyasındadır.

## Ön koşullar

1. Değişiklik bu deponun `main` dalına birleşmiş olmalıdır.
2. RM dosyayı yalnız `origin/main` dalından alır. Yan daldan ve PR dalından kurulum yapılmaz.
3. RM kurulumdan önce `git fetch origin` çalıştırır.
4. RM kurulacak commit kodunu göreve yazar.

## Kurulum adımları

1. RM ilgili testleri `origin/main` kopyasında çalıştırır. Testler geçmezse kurulum yapılmaz.
   Örneğin havuz testleri README dosyasının "Testler" bölümündeki komutla çalışır.
2. Havuz betiği değişiyorsa RM yalıtılmış bir deneme yapar.
   Deneme geçici bir `CLAUDE_HAVUZ_DIR` klasöründe çalışır.
   Canlı `durum` klasörü bu denemede değişmez.
3. RM eski canlı dosyanın yedeğini alır.
   Yedek `~/Documents/paperclip-yedek/<ad>-<tarih>/` klasörüne girer.
   RM yedeğin yolunu göreve yazar.
4. RM yeni dosyayı canlı dosyanın yanına `.yeni` ekiyle kopyalar.
   Örneğin dosyanın adı `claude.yeni` olur.
5. RM yeni dosyanın izinlerini eski dosyayla aynı yapar.
   Örneğin çalıştırma izni korunur.
6. RM yeni dosyayı tek adımda `mv` komutuyla yerine koyar.
7. RM iki dosyanın `shasum -a 256` çıktısını alır.
   Birinci dosya canlı kopyadır.
   İkinci dosya `git show origin/main:<yol>` çıktısıdır.
   İki değer aynı olmalıdır. RM iki değeri de göreve yazar.

## Kurulumdan sonra denetim

1. Kurulumdan sonra en az bir Claude ajanının çalışması başarıyla bitmelidir.
2. RM bu çalışmanın kaydını göreve yazar.
3. RM kurulumdan sonraki çalışmalarda hata sayısına bakar.
   Örneğin kota dışı nedenle düşen çalışma var mı diye bakar.

## Geri dönüş

Ajanlar kurulumdan sonra hata verirse RM hemen geri döner.

1. RM yedeği canlı dosyanın yanına `.geri` ekiyle kopyalar.
2. RM bu dosyayı `mv` komutuyla yerine koyar.
3. RM canlı dosyanın `shasum` değerini yedekle karşılaştırır. İki değer aynı olmalıdır.
4. RM geri dönüşü ve nedenini göreve yazar.
5. RM düzeltme işini PR yazarının PO ajanına verir.

## Yasaklar

- Canlı kopyada elle düzeltme yapılmaz. Her değişiklik önce PR ile `main` dalına girer.
- Havuzun `durum` klasöründeki işaret dosyalarına kurulum sırasında dokunulmaz.
- Gizli bilgi göreve ve yoruma yazılmaz. Örneğin token ve hesap anahtarı yazılmaz.
- Kurulum için zamanlanmış iş kurulmaz. Cron, launchd ve zamanlı uyanma kullanılmaz.
- Kurulum arka planda bekleyen bir işle bırakılmaz.
