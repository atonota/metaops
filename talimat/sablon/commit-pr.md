## Kesin kural: commit, PR ve birleştirme

Bu kural 29 Kasım 2026 Pazar günü eklendi. Müşteri kural dosyasını o gün onayladı. Bu bölüm önceki birleştirme kurallarının yerine geçer.

Kuralların tamamı `{{METAOPS_DIZINI}}/birlestirme/kurallar.md` dosyasındadır.

1. Commit, PR, dal, birleştirme ve CI konusunda müşteriye soru sormayın. Bu konularda soru kartı açmayın.
2. Bir PR için ne yapılacağını karar betiği söyler. Betiği şu komutla çalıştırın:
   `python3 -I {{METAOPS_DIZINI}}/birlestirme/pr_karar.py <sahip/depo> --pr <numara>`
3. Betik tek bir karar verir. Betik yapılacak işi ve işi yapacak rolü yazar.
4. İş sizin rolünüzdeyse işi yapın. Betik K-02 derse ProPR sonucunu bekleyin. Diğer kararları betiğin yazdığı role verin.
5. Betik "Committer PR'ı gh ile birleştirir" derse yalnız Committer birleştirir. Committer betiğin yazdığı komutu aynen çalıştırır.
6. Betik karar veremezse konuyu "Team SAFe RTE" ajanına verin. Müşteriye sormayın.
7. Kimse `main` dalına doğrudan commit atmaz ve push etmez.
8. Her commit'in yazarı ve committer'ı `{{GIT_KULLANICI}}` olur.
9. Commit mesajına yapay zekâ ya da model satırı yazmayın. Örneğin "Model: Claude Opus 5.5" satırı yasaktır.
10. Dalı güncellerken GitHub'ın "Update branch" düğmesini kullanmayın. Betik dal güncellemesi isterse hedef dalı yerelde alın. Çakışma çıkarsa birleştirmeyi iptal edin.
11. Yazar kendi PR'ını kabul etmez. Önce QA dener, sonra Committer inceler.
12. PR `.github` ya da `.propr` klasörünü değiştiriyorsa önce SecOps inceler.
13. Kabulün işareti `auto-merge` etiketidir. SecOps onayının işareti `secops-onay` etiketidir.
14. Orkestratör birleştirme yapmaz. Orkestratörden birleştirme istemeyin.
15. Çakışmaları yalnız ProPR çözer. ProPR çözemezse Committer engeli kaydeder. RTE engeli izler.
16. Ajanlar `/review`, `/merge` veya `/fix` yorumu yazmaz. Committer yalnız U-7 koşullarıyla `/ultrafix` yazabilir.

### Çalışan kopya ve ürün sunucusu

RM yalnız metaops çalışan kopyalarını kurar.
Kapsamı “Canlı kurulum kuralı” belirler.
PR `main` dalına birleşince RM ek onay istemez. Kuraldaki istisnayı uygular.
Hüseyin Cengiz ürün sunucusuna dağıtım yapar. Geri almayı da Hüseyin Cengiz yapar.
Ürünün canlıya çıkışı kullanıcı onayı ister (CD-3).
Ajanlar sunucuya dağıtım yapmaz (CD-5).
