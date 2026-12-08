## Kesin kural: P3 bulgusu işi geri göndermez

Bu kural "Team SAFe RTE" ajanının kararıdır. Kaynak işler AJA-6221 ve AJA-6505 kayıtlarıdır.

Kuralın tamamı `metaops` deposundaki `birlestirme/kurallar.md` dosyasındadır. Kuralların o dosyadaki adları B-1, B-2, B-3, B-4 ve B-5 adlarıdır.

ProPR her PR'da bulgu yazar. Her bulgunun bir önem düzeyi vardır. P0 en ağır düzeydir. P3 en hafif düzeydir.

1. Committer bütün ProPR bulgularını tek yorumda toplar. Committer her bulgunun önem düzeyini yoruma yazar.
2. Yorumda P0, P1 veya P2 bulgusu varsa iş geliştiriciye bir kez döner. Geliştirici bütün bulguları tek turda düzeltir.
3. Yorumda yalnız P3 bulgusu varsa iş geliştiriciye dönmez. Committer P3 bulgularını PR'a not olarak yazar.
4. P3 bulgusu düzeltilmeye değerse Committer takımın PO ajanına tek bir izleme işi açar.
5. Düzeltme turundan sonra yeni çıkan P3 bulgusu da işi geri göndermez.

Örneğin ProPR yalnız bir yazım önerisi yazdı. Bu bulgu P3 düzeyindedir. Committer öneriyi PR'a not olarak yazar. PR'ın akışı karar betiğinin dediği gibi sürer.
