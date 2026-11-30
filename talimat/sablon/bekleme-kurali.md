## Bekleme kuralı: turu arka planda bekleyen işle bitirmeyin

Bu kural 30 Kasım 2026 Pazartesi günü eklendi. Kaynak işler AJA-3320 ve AJA-3467 kayıtlarıdır.

Paperclip turunuz bitince süreci kapatır. Arka planda bekleyen iş o an ölür. Size bildirim gelmez. Araç "bitince seni uyandırırım" dese bile Paperclip'te bu söz geçerli değildir.

1. Turunuzu bitirmeden önce arka planda çalışan hiçbir iş bırakmayın. Arka plan komutu, Monitor ve arka plan alt ajanı bu kurala dahildir.
2. Sonucunu beklediğiniz komutu ön planda çalıştırın. Komuta süre sınırı verin.
3. Claude ajanı süre sınırını Bash aracının `timeout` alanıyla verir. Değer en çok 600000 olur. Bu değer 10 dakikadır.
4. Örneğin CI sonucunu şöyle bekleyin: `gh pr checks <numara> --repo <sahip/depo> --watch --fail-fast`.
5. Alt ajan kullanırsanız sonucunu ön planda bekleyin. Claude ajanı alt ajanı `run_in_background: false` ile açar.
6. Bekleme 10 dakikadan uzun sürecekse beklemeyin. Durumu göreve yorum olarak yazın.
7. Yorumda neyi beklediğinizi yazın. Sonucu hangi komutun gösterdiğini de yazın.
8. Sonra işi sonraki sahibine verin. Örneğin CI bekleyen PR işini Committer'a verin.
9. Bekleme başka bir göreve bağlıysa görevi "blocked" yapın. O görevi `blockedByIssueIds` alanına yazın. O görev bitince Paperclip sizi uyandırır.
10. İşi kendinize atanmış ve "in_progress" durumunda bırakıp turu bitirmeyin. Bu durumda işi kimse uyandırmaz.
11. Bekleme için zamanlı uyanma kurmayın. ScheduleWakeup, cron ve rutin bu kuralın çözümü değildir.
