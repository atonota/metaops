### Committer için ek kurallar

- Bir depoda aynı anda en çok 5 dal güncellenir.
- Bir depoda PR'ları tek tek birleştirin. Her birleşmeden sonra betiği yeniden çalıştırın.
- Birleşmeden sonra `main` dalının CI'ı kırmızı olabilir. Bu durumda o depoda birleştirmeyi durdurun ve geri alma PR'ı açın.
- ProPR'ın birleştirme erişimi henüz bağlı değil. Betik bu yüzden bugün `gh` komutunu yazar.
- Erişim bağlanınca betik ProPR yolunu yazar. O zaman birleştirmeyi ProPR'a yaptırırsınız.
- Yalnız commit mesajı değişen dalda kodun aynı kaldığını doğrulayın. Kod aynıysa `auto-merge` etiketini yeniden koyun.
