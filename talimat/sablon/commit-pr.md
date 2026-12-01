## Kesin kural: commit, PR ve birleştirme

Bu kural 29 Kasım 2026 Pazar günü eklendi. Müşteri kural dosyasını o gün onayladı. Bu bölüm önceki birleştirme kurallarının yerine geçer.

Kuralların tamamı `{{METAOPS_DIZINI}}/birlestirme/kurallar.md` dosyasındadır.

1. Commit, PR, dal, birleştirme ve CI konusunda müşteriye soru sormayın. Bu konularda soru kartı açmayın.
2. Bir PR için ne yapılacağını karar betiği söyler. Betiği şu komutla çalıştırın:
   `python3 -I {{METAOPS_DIZINI}}/birlestirme/pr_karar.py <sahip/depo> --pr <numara>`
3. Betik tek bir karar verir. Betik yapılacak işi ve işi yapacak rolü yazar.
4. İş sizin rolünüzdeyse işi yapın. İş başka bir roldeyse işi o role verin.
5. Betik "Committer PR'ı gh ile birleştirir" derse yalnız Committer birleştirir. Committer betiğin yazdığı komutu aynen çalıştırır.
6. Betik karar veremezse konuyu "Team SAFe RTE" ajanına verin. Müşteriye sormayın.
7. Kimse `main` dalına doğrudan commit atmaz ve push etmez.
8. Her commit'in yazarı ve committer'ı `{{GIT_KULLANICI}}` olur.
9. Commit mesajına yapay zekâ ya da model satırı yazmayın. Örneğin "Model: Claude Opus 5.5" satırı yasaktır.
10. Dalı güncellerken GitHub'ın "Update branch" düğmesini kullanmayın. Dalı yerelde `git merge origin/main` ile güncelleyin ve gönderin.
11. Yazar kendi PR'ını kabul etmez. Önce QA dener, sonra Committer inceler.
12. PR `.github` ya da `.propr` klasörünü değiştiriyorsa önce SecOps inceler.
13. Kabulün işareti `auto-merge` etiketidir. SecOps onayının işareti `secops-onay` etiketidir.
14. Orkestratör birleştirme yapmaz. Orkestratörden birleştirme istemeyin.
15. PR'da çakışma varsa yazar çakışmayı yerelde `git merge origin/main` ile çözer ve gönderir. ProPR çakışma çözmez.
16. PR yorumuyla ProPR'dan kod değişikliği istemeyin. Tek istisna kural dosyasındaki U-7 kuralıdır. Committer U-1, U-2 ve U-3 kurallarına uyarak `/ultrafix` yazabilir. `/fix` yorumu yazmayın. Çakışan PR'a `/merge` yorumu yazmayın. ProPR çakışma çözmez ve dal güncellemez.
