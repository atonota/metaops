"""Pure helpers for the Agentix task queue: task selection, prompt, result parsing.

No Temporal import here, so the workflow sandbox and the tests can load it.
"""

import json
import urun
import re

# Antigravity slots use the turksab.yonetim Google account (never the default one).
# Each slot is one model with its own quota.
AGY_MODELLERI = {"agy-opus": "claude-opus-5-5-high", "agy-gemini": "gemini-4-carbon-high"}
IZINLI_HESAPLAR = ("02", "03", "04", "05") + tuple(AGY_MODELLERI)
ACIK_DURUMLAR = ("todo", "backlog", "blocked", "in_progress", "in_review")
ONCELIK_SIRASI = {"critical": 0, "high": 1, "medium": 2, "low": 3}

SONUC_RE = re.compile(r"^\s*TQ_SONUC:\s*(PR|GEREKSIZ|KAPSAM_DISI|YEREL)\s*(.*)$", re.M)
SONUC_TURU = {"YEREL": "yerel", "PR": "pr", "GEREKSIZ": "gereksiz", "KAPSAM_DISI": "kapsam_disi"}
# Fallback for archived AJA records only.
DEPO = "atonota/corecore"
ENGEL_RE = re.compile(r"^\s*PROPR_BLOCKED:\s*(.*)$", re.M)
LIMIT_RE = re.compile(
    r"hit your (?:[\w-]+ )?limit|usage limit reached|out of (?:extra )?usage|limit reached|"
    r"resource[_ ]exhausted|quota (?:exceeded|reached)",
    re.I,
)
AUTH_RE = re.compile(
    r"failed to authenticate|invalid api key|not logged in|please run /login", re.I
)

SUREC_RE = re.compile(
    r"(K-\d+ kayd|SecOps|incelemesi|Committer|\bRTE\b|\bQA\b|engel|kırmızı|çakışma|yeniden aç|"
    r"\bkapat|devir|kanıt|onay|yorum|rapor|PR\s*#?\d+)",
    re.I,
)
ERTELENEN_RE = re.compile(
    r"(\bidp\b|idpass|idp pass|keycloak|yapay zek|\bAI\b|model geçid|gateway|\bLLM\b)", re.I
)


def sonuc_oku(cikti):
    """Read the agent's final result from its output text."""
    cikti = cikti or ""
    satirlar = []
    for m in SONUC_RE.finditer(cikti):
        satirlar.append((m.start(), SONUC_TURU[m.group(1)], m.group(2).strip()))
    for m in ENGEL_RE.finditer(cikti):
        satirlar.append((m.start(), "engel", m.group(1).strip()))
    if satirlar:
        _, tur, ayrinti = max(satirlar)
        return {"tur": tur, "ayrinti": ayrinti}
    if AUTH_RE.search(cikti):
        return {"tur": "giris", "ayrinti": cikti.strip()[-300:]}
    if LIMIT_RE.search(cikti):
        return {"tur": "kota", "ayrinti": cikti.strip()[-300:]}
    return {"tur": "hata", "ayrinti": cikti.strip()[-300:] or "boş çıktı"}


def sinif(baslik):
    """Classify a task title: surec (process), ertelenen (post-MVP) or gelistirme."""
    if SUREC_RE.search(baslik):
        return "surec"
    if ERTELENEN_RE.search(baslik):
        return "ertelenen"
    return "gelistirme"


def gorev_sec(dokum, proje_kimligi, sinif_suz=True):
    """Pick open development leaf tasks of one project, most urgent first.

    With sinif_suz=False the title rule is skipped and every open leaf task is returned.
    """
    ustler = {g.get("parentId") for g in dokum if g.get("parentId")}
    secilen = [
        g
        for g in dokum
        if g.get("projectId") == proje_kimligi
        and g.get("status") in ACIK_DURUMLAR
        and g.get("id") not in ustler
        and (not sinif_suz or sinif(g.get("title", "")) == "gelistirme")
    ]
    secilen.sort(key=lambda g: (ONCELIK_SIRASI.get(g.get("priority"), 9), g.get("issueNumber") or 0))
    return [
        {
            "kimlik": g["identifier"],
            "baslik": g.get("title", ""),
            "aciklama": g.get("description") or "",
            "oncelik": g.get("priority") or "",
        }
        for g in secilen
    ]


def gorev_dosyasi_oku(yol, proje_kimligi):
    with open(yol, encoding="utf-8") as f:
        return gorev_sec(json.load(f), proje_kimligi)


def agy_modeli(hesap):
    """Model name for an Antigravity slot, None for a Claude account."""
    return AGY_MODELLERI.get(hesap)


def hesaplari_dogrula(hesaplar):
    """Only Claude 02-05 and the Antigravity slots may run agents. Account 01 is forbidden."""
    for h in hesaplar:
        if h not in IZINLI_HESAPLAR:
            raise ValueError("izinsiz hesap: %s" % h)
    return list(hesaplar)


ORTAK_KURALLAR = """
Depo kuralı:
- Yalnız atonota/corecore deposunda çalış. Bu deponun eski adı metafrappe/backend idi.
- Görev başka bir depoyu değiştirmeyi istiyorsa hiçbir şey değiştirme. Son satıra "TQ_SONUC: KAPSAM_DISI <depo ve neden>" yaz.
- Yalnız corecore yazılımını geliştir. Görev corecore'un kodunu, testini ya da kendi belgesini değiştirmiyorsa onu yapma.
- Şu işler de kapsam dışıdır: süreç, hesap, sunucu, ProPR, Paperclip ve başka depolardaki PR'lar. Örneğin başka depodaki PR'ları temizlemek kapsam dışıdır.
- Kapsam dışı görevde hiçbir şey değiştirme. Son satıra "TQ_SONUC: KAPSAM_DISI <neden>" yaz.

Genel kurallar:
- Deponun AGENTS.md ve CLAUDE.md dosyalarını oku ve uygula.
- Önce düşen testi yaz. Sonra kodu yaz. Testleri çalıştır.
- Commit at. --no-verify kullanma. Yazar korumasını ve core.hooksPath ayarını değiştirme.
- PR'ı birleştirme. gh pr merge komutunu çalıştırma. main dalına push etme. PR'ı ProPR inceler ve birleştirir.
- GitHub'da yeni iş kaydı açma. İkinci bir PR açma.
- Sunucuya bağlanma ve dağıtım yapma. Zamanlanmış iş kurma.

CI kuralları:
1. PR'ı gönderince CI denetimlerinin bitmesini bekle. Komut: gh pr checks <PR adresi> --watch
2. Bir denetim düşerse nedenini oku. Örneğin: gh run view <çalışma kimliği> --log-failed
3. Düzeltmeyi aynı dala commit et ve gönder. Sonra denetimleri yeniden bekle.
4. Düzeltmeyi en çok 3 tur yap.
5. onay-kapisi denetimi SecOps onayı bekler. Bu denetimi düzeltmeye çalışma.
   security denetimi yalnız Pillow uyarısı GHSA-rr9w-vmjp-9cg9 yüzünden düşüyorsa bunu düzeltmeye çalışma. Bu uyarıyı corecore PR #468 kaldırır. Bu düşüşü engel sayma.
6. Öteki bütün denetimler geçince son satıra "TQ_SONUC: PR <PR adresi>" yaz.
7. 3 turdan sonra bir denetim hâlâ düşüyorsa son satıra "PROPR_BLOCKED: CI düşüyor. <denetim adı>: <neden>. PR: <PR adresi>" yaz.

Engel kuralı:
- Görev başka bir engel yüzünden bitemezse yerel kodu ve testleri koru. Son satıra "PROPR_BLOCKED: <engel ve gereken şey>" yaz.
"""

ISTEM = """Sen Agentix görev kuyruğunun ajanısın. Aşağıdaki tek görevi yap.

Görev kimliği: {kimlik}
Görev başlığı: {baslik}

Görevin açıklaması:
{aciklama}

Adımlar:
1. Bu görev 2 Aralık 2026 Çarşamba günü Paperclip'te yazıldı. Paperclip kapatıldı. Açıklamadaki Paperclip adımlarını uygulama.
2. Önce görevin hâlâ gerekli olduğunu denetle. Güncel ana dala ve ilgili PR'lara bak.
3. Görev gereksizse hiçbir şey değiştirme. Son satıra "TQ_SONUC: GEREKSIZ <neden>" yaz.
4. Görev gerekliyse atonota/corecore deposunu bu klasöre klonla.
5. Yeni dal aç. Dal adı "tq/{dal}-" ile başlasın.
6. İşi yap. Dalı gönder ve main dalına tek bir PR aç. PR açıklamasına görev kimliğini, testleri ve her komutun sonucunu yaz.
7. Aşağıdaki CI kurallarını uygula.
""" + ORTAK_KURALLAR

DUZELTME_ISTEMI = """Sen Agentix görev kuyruğunun ajanısın. Açık bir PR'ın düşen CI denetimlerini düzelt.

PR: {pr}
PR'ın görevi: {baslik}

Adımlar:
1. atonota/corecore deposunu bu klasöre klonla.
2. PR'ın dalına geç. Komut: gh pr checkout {pr}
3. Yalnız bu PR'ın dalında çalış. Başka dal ve başka PR oluşturma.
4. Önce ana dalı dala birleştir. Komut: git merge origin/main. Çakışma çıkarsa çöz.
5. Düşen denetimlerin nedenini oku ve düzelt. PR'ın amacını değiştirme.
6. Aşağıdaki CI kurallarını uygula.
""" + ORTAK_KURALLAR


ENGEL_EKI = """
Bu görev daha önce bir engelde durdu. Senin işin engeli kaldırıp görevi bitirmek.

Önceki engel: {engel}

Engel kuralları:
- Bu görev için daha önce açılmış bir PR varsa yeni PR açma. O PR'ın dalında çalış. Komut: gh pr checkout <PR adresi>
- Proje sahibi kararları ajana bıraktı (D-10). Karar gerekiyorsa en güvenli ve en yalın seçeneği seç. Kararı gerekçesiyle PR açıklamasına yaz. Gerekirse docs/kararlar/ klasörüne karar notu yaz.
- Kullanıcıya soru sorma. "Kullanıcı karar vermeli" diye durma.
- Paperclip kapandı. Paperclip'teki inceleme, PO ve SecOps adımlarını bekleme. Bu adımları atladığını PR açıklamasına yaz.
- Geçerli bir ürün kararı işi MVP dışında tutuyorsa kararı değiştirme. Örneğin O-45 ve AJA-4564 böyle kararlardır. Bu durumda son satıra "TQ_SONUC: GEREKSIZ Ertelendi: <karar ve neden>" yaz.
- Görev başka bir işin ana dala girmesini bekliyorsa önce o işin açık PR'ını bul. Açık PR varsa yeni dalını o PR'ın dalından aç. PR açıklamasına "Önce #<numara> birleşmeli." yaz.
- Beklenen iş corecore içinde ve küçükse aynı PR'da yap. İş büyükse son satıra "PROPR_BLOCKED: <eksik iş>" yaz.
- Sunucuya bağlanma. Canlı sunucu denemesi gerekiyorsa aynı denemeyi yerel Colima ortamında yap. Denemeyi test olarak yaz.
- Düşen test bu PR'dan gelmiyorsa ve kararsızsa önce denetimi yeniden çalıştır. Komut: gh run rerun <çalışma kimliği> --failed. Test yine düşerse testi kararlı yap.
"""


def istem_yaz(gorev):
    if not gorev["kimlik"].startswith("AJA-"):
        return urun.istem(gorev)
    if gorev.get("duzelt_pr"):
        istem = DUZELTME_ISTEMI.format(pr=gorev["duzelt_pr"], baslik=gorev.get("baslik") or "(başlık yok)")
    else:
        istem = ISTEM.format(
            kimlik=gorev["kimlik"],
            baslik=gorev["baslik"],
            aciklama=gorev.get("aciklama") or "(açıklama yok)",
            dal=gorev["kimlik"].lower(),
        )
    if gorev.get("engel"):
        istem += ENGEL_EKI.format(engel=gorev["engel"])
    return istem


def yeniden_denenecekler(sonuclar):
    """Retry entries for blocked and failed tasks. The retry keeps the task id."""
    return [
        {"kimlik": kimlik, "engel": v.get("ayrinti") or "(neden yazılmadı)"}
        for kimlik, v in sonuclar.items()
        if v.get("tur") in ("engel", "hata")
    ]


def duzeltme_gorevleri(sonuclar, kirmizi_urller, basliklar, depo=None):
    """Fix tasks for PRs whose CI fails. A PR gets at most one fix task."""
    gorevler = []
    for kimlik, v in sonuclar.items():
        if v.get("tur") != "pr" or kimlik.endswith("-ci"):
            continue
        url = v.get("ayrinti", "")
        if url not in kirmizi_urller or (kimlik + "-ci") in sonuclar:
            continue
        if depo and not url.startswith("https://github.com/%s/pull/" % depo):
            continue
        gorevler.append(
            {"kimlik": kimlik + "-ci", "baslik": basliklar.get(kimlik, ""), "aciklama": "", "oncelik": "high", "duzelt_pr": url}
        )
    return gorevler


def _ana_kimlik(kimlik):
    return kimlik[:-3] if kimlik.endswith("-ci") else kimlik


def liste_farki(durum, hepsi, siniflar):
    """Waiting tasks to take out and backend tasks to add.

    siniflar maps a task id to {"karar": "backend" or "disari", "mvp": "mvp" or "sonra"}.
    Only a task classified "backend" stays; a fix task follows its main task.
    New backend tasks keep the order of hepsi, MVP tasks first.
    """
    def backend_mi(kimlik):
        if kimlik.startswith(("CC-", "ID-")):
            return True
        return (siniflar.get(_ana_kimlik(kimlik)) or {}).get("karar") == "backend"

    cikar = [k for k in durum["bekleyen_kimlikler"] if not backend_mi(k)]
    bilinen = set(durum["bilinen"])
    yeni = [g for g in hepsi if g["kimlik"] not in bilinen and backend_mi(g["kimlik"])]
    yeni.sort(key=lambda g: siniflar[g["kimlik"]].get("mvp") == "sonra")
    return cikar, yeni
