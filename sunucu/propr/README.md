# ProPR b3d kurulumu

ProPR, PR'ları güncelleyen ve birleştiren araçtır. Proje sahibi 23 Aralık 2026 Çarşamba günü ProPR'ın b3d sunucusunda çalışmasını istedi. Tek ProPR hem corecore hem idpass depolarını birleştirir. Kapasite 8'dir.

## Ne nerede

| Parça | Yer |
| --- | --- |
| Container'lar | b3d, adları `propr-*`, ağ `propr-net` |
| Veri ve ayar | `/srv/propr` (yalnız root okur) |
| Ajan hesapları | `/srv/propr/home/agent-credentials` |
| API ve arayüz | b3d `127.0.0.1:4000` ve `127.0.0.1:5173` |
| GitHub webhook | `https://b3d.tail943ef4.ts.net/webhook` |

İnternete yalnız `/webhook` yolu açıktır. Bu yolu Tailscale Funnel açar. Öteki yollar 404 döner. İmzasız istek 401 alır.

## Bu klasördeki araçlar

| Dosya | Görevi |
| --- | --- |
| `Dockerfile.b3d` | Uygulama imajını amd64 için kurar |
| `uret.py` | Mac'teki container ayarlarını okur, yolları `/srv/propr` altına çevirir |
| `baslat.py` | b3d'de container'ları başlatır ya da durdurur |
| `db_ayar.py` | Kapasiteyi 8 yapar ve idpass'i izlenen depolara ekler |

Araçlar gizli değeri ekrana yazmaz. Gizli değer yalnız root'un okuduğu dosyalarda durur.

## Kapasite

- `settings.worker_concurrency` değeri 8'dir.
- `PROPR_AGENT_RUN_LIMIT` değeri 8'dir.
- Genel sınır değişince `PROPR_AGENT_RUN_GENERATION` değeri de artırılır. Şu an değer 1'dir.
- Docker sunucusu değişince Redis'teki `propr:agent-admission:{...}:config` anahtarı silinir. ProPR ilk ajan başlatmada yeni kaydı yazar. Silmeden önce çalışan ajan olmadığını denetleyin.
- corecore'un kendi sınırı `.propr/workflow.yml` dosyasındadır: 3 hat.

## Birleştirme

ProPR yalnız `auto-merge` etiketli PR'ı kendisi birleştirir. Bu kural ProPR'ın kaynak kodundadır: `checkRunHelpers.ts`.

23 Aralık 2026 Çarşamba günü ProPR idpass'te üç PR'ı birleştirdi: #10, #35 ve #36. Bu birleştirmelerin commit yazarı `atonota-propr-gate[bot]` oldu. Dalı ana dalla güncelleyen commit'in yazarı da bot oldu.

Proje sahibinin 27 Kasım 2026 kuralı bu commit'lerde karacaismail kimliğini ister. Bu yüzden otomatik birleştirme durduruldu:

- Kuyruk işçisi yalnız `propr` etiketini koyar.
- Açık PR'lardan `auto-merge` etiketi kaldırıldı.
- PR'ları proje sahibi ya da yetkili bir kişi birleştirir.

Proje sahibi bu commit'ler için istisna verirse işçi yeniden `auto-merge` etiketi koyabilir.

## Nasıl durdurulur

```bash
ssh b3d python3 -I /srv/propr/baslat.py durdur
```

Webhook kapısını kapatmak için:

```bash
ssh b3d tailscale funnel --https=443 off
```

Kapı kapanınca GitHub olayları ProPR'a ulaşmaz.

## Mac'teki eski kurulum

Mac'teki ProPR container'ları durduruldu ama silinmedi. Geri dönmek için iki adım gerekir:

1. b3d'deki ProPR'ı durdurun.
2. GitHub App'in webhook adresini eski Mac adresine çevirin.

Mac'teki veri 23 Aralık 2026 Çarşamba günü saat 15:30'daki halinde kaldı.
