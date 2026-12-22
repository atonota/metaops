# Açık PR ihlallerini beşerli dalgayla düzeltme planı (AJA-3263)

Bu belge `AJA-3226` planının 2.5 adımı için hazırlandı.
Amaç, açık PR'lardaki `K-07` ve `K-08` ihlallerini sıfıra indirmektir.
İhlaller sıfır olunca `commit_audit_mode` ayarı `durdur` değerine geçer.

## Yöntem

Karar betiği ilk uyan kuralda durur.
Örneğin çakışma ya da eski dal varsa `K-07` gizli kalır.
`birlestirme/ihlal_dalgasi.py` aracı her açık PR'ın bütün commit listesini tarar.
Araç yeni kural yazmaz.
Araç doğrudan `pr_karar.py` içindeki `commit_violations` kodunu çağırır.

Ölçüm ve dalga listesi şu komutla üretilir:

```bash
python3 -I birlestirme/ihlal_dalgasi.py atonota/corecore atonota/corecore-web atonota/metaops atonota/safeboard karacaismail/frappesetup
```

## Güncel ölçüm (22 Aralık 2026)

Beş depodaki bütün açık PR'lar 22 Aralık 2026 Salı günü ölçüldü.

| Depo | Açık PR | İhlalli PR | Commit ihlali |
| --- | --- | --- | --- |
| `atonota/corecore` | 55 | 10 | 24 |
| `atonota/corecore-web` | 17 | 4 | 10 |
| `atonota/metaops` | 26 | 1 | 2 |
| `atonota/safeboard` | 18 | 0 | 0 |
| `karacaismail/frappesetup` | 15 | 0 | 0 |
| Toplam | 131 | 15 | 36 |

- Toplam 15 açık PR'da 36 commit ihlali vardır.
- İhlallerin 35 tanesi `K-07` yasak satır ihlalidir.
- İhlallerin 1 tanesi `K-08` committer kimliği ihlalidir (`atonota/corecore#74`).

## Beşerli dalga planı

15 ihlalli PR üç dalgaya bölündü.
Her dalgada en çok 5 PR vardır.

### 1. dalga (5 PR)

| Sıra | PR | Dal | İş | Yazar kaydı | GitHub yazarı | Kurallar | İhlal sayısı |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `atonota/corecore#55` | `pc/aja119-record-sharing` | AJA-119 | kayıt yok | `karacaismail` | `K-07` | 3 |
| 2 | `atonota/corecore#74` | `pc/aja2287-trial-invite` | AJA-2287, AJA-3545, AJA-3546, AJA-3547 | `b80439e5-fd59-4223-bfeb-f3fe5ba858cd` | `karacaismail` | `K-07`, `K-08` | 2 |
| 3 | `atonota/corecore#78` | `pc/aja2370-operator-identity` | AJA-98, AJA-2203, AJA-2370 | `b80439e5-fd59-4223-bfeb-f3fe5ba858cd` | `karacaismail` | `K-07` | 3 |
| 4 | `atonota/corecore#89` | `pc/aja2411-job-status-events` | AJA-2411, AJA-2432 | kayıt yok | `karacaismail` | `K-07` | 1 |
| 5 | `atonota/corecore#237` | `pc/aja2493-personal-data-request` | AJA-2493 | `b80439e5-fd59-4223-bfeb-f3fe5ba858cd` | `karacaismail` | `K-07` | 4 |

### 2. dalga (5 PR)

| Sıra | PR | Dal | İş | Yazar kaydı | GitHub yazarı | Kurallar | İhlal sayısı |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 6 | `atonota/corecore#249` | `fix/aja6597-tenant-health` | AJA-6597 | `a9ebd045-4d65-46d6-b087-b360276a9a62` | `karacaismail` | `K-07` | 1 |
| 7 | `atonota/corecore#254` | `feat/aja97-i18n-pagination` | AJA-97 | kayıt yok | `karacaismail` | `K-07` | 2 |
| 8 | `atonota/corecore#260` | `pc/aja6780-pass-host` | AJA-6687, AJA-6780 | `7cb980f5-d588-4d48-9929-3850129572de` | `karacaismail` | `K-07` | 2 |
| 9 | `atonota/corecore#290` | `feat/aja7049-g51-pdf-guard` | AJA-7049 | `51690200-a880-4446-a6e5-85288c420d2e` | `karacaismail` | `K-07` | 3 |
| 10 | `atonota/corecore#292` | `feat/aja7050-g153-kiraci-ozellestirme` | AJA-7050 | kayıt yok | `karacaismail` | `K-07` | 3 |

### 3. dalga (5 PR)

| Sıra | PR | Dal | İş | Yazar kaydı | GitHub yazarı | Kurallar | İhlal sayısı |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 11 | `atonota/corecore-web#33` | `pc/aja2492-ozellestirme` | AJA-2492 | `b8a4e684-adf0-42d9-9681-fd0a4c446bde` | `karacaismail` | `K-07` | 6 |
| 12 | `atonota/corecore-web#37` | `fe/aja1745-pencere-dar-alan` | AJA-1745, AJA-2517 | `232b482e-7230-42fd-b36a-f2c762c2eb70` | `karacaismail` | `K-07` | 1 |
| 13 | `atonota/corecore-web#89` | `pc/aja5004-depo-adi` | AJA-4566, AJA-5004 | `47f46b17-eeb6-4444-aa01-bdf4c4febefc` | `karacaismail` | `K-07` | 2 |
| 14 | `atonota/corecore-web#94` | `fe/aja5333-vergi-durumu` | AJA-1761, AJA-5333 | `f4aca62f-2716-445b-b0d4-79134aec2809` | `karacaismail` | `K-07` | 1 |
| 15 | `atonota/metaops#95` | `pc/aja6584-devir-notu` | AJA-6584 | `1851489f-c381-409f-84d3-c8e8bc43a467` | `karacaismail` | `K-07` | 2 |

## Düzeltme ve yeniden ölçüm kuralları

1. Her PR'ı kendi yazarı kendi dalında düzeltir.
2. Bu PR başka açık PR dallarına dokunmaz. Görev kuyruğu tek PR açmaya izin verir.
3. `K-07` ihlalinde yazar commit mesajındaki yasak satırı siler.
4. `K-08` ihlalinde yazar GitHub düğmesi commit'ini yerelde yeniden oluşturur.
5. Her commit'in yazarı ve committer'ı `karacaismail` olur.
6. Yazar düzeltilen dalı `--force-with-lease` seçeneğiyle gönderir.
7. Çakışmasız dal güncellemesi yerelde `git merge origin/main` ile yapılır (`K-05`).
8. Güncel `K-02` kuralına göre çakışmayı yalnız ProPR çözer (`AJA-7082`).
9. ProPR çakışma ve Ultrafix commit'ine model satırı ekler (`U-5`). Döngü bitince yazar bu satırı `U-6` kuralına göre siler.
10. Her dalga bitince `ihlal_dalgasi.py` yeniden çalıştırılır.
11. Son ölçümde ihlalli PR sayısı `0` olunca `commit_audit_mode` ayarı `durdur` yapılır.
