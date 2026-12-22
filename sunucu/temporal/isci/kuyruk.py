"""Pure helpers for the Agentix task queue: task selection, prompt, result parsing.

No Temporal import here, so the workflow sandbox and the tests can load it.
"""

import json
import re

# Antigravity slots use the turksab.yonetim Google account (never the default one).
# Each slot is one model with its own quota.
AGY_MODELLERI = {"agy-opus": "claude-opus-5-5-high", "agy-gemini": "gemini-4-carbon-high"}
IZINLI_HESAPLAR = ("02", "03", "04", "05") + tuple(AGY_MODELLERI)
ACIK_DURUMLAR = ("todo", "backlog", "blocked", "in_progress", "in_review")
ONCELIK_SIRASI = {"critical": 0, "high": 1, "medium": 2, "low": 3}

SONUC_RE = re.compile(r"^\s*TQ_SONUC:\s*(PR|GEREKSIZ)\s*(.*)$", re.M)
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
        satirlar.append((m.start(), "pr" if m.group(1) == "PR" else "gereksiz", m.group(2).strip()))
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


def gorev_sec(dokum, proje_kimligi):
    """Pick open development leaf tasks of one project, most urgent first."""
    ustler = {g.get("parentId") for g in dokum if g.get("parentId")}
    secilen = [
        g
        for g in dokum
        if g.get("projectId") == proje_kimligi
        and g.get("status") in ACIK_DURUMLAR
        and g.get("id") not in ustler
        and sinif(g.get("title", "")) == "gelistirme"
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


ISTEM = """Sen Agentix görev kuyruğunun ajanısın. Aşağıdaki tek görevi yap.

Görev kimliği: {kimlik}
Görev başlığı: {baslik}

Görevin açıklaması:
{aciklama}

Kurallar:
1. Bu görev 2 Aralık 2026 Çarşamba günü Paperclip'te yazıldı. Paperclip kapatıldı. Açıklamadaki Paperclip adımlarını uygulama.
2. Önce görevin hâlâ gerekli olduğunu denetle. Güncel ana dala ve ilgili PR'lara bak.
3. Görev gereksizse hiçbir şey değiştirme. Son satıra "TQ_SONUC: GEREKSIZ <neden>" yaz.
4. Görev gerekliyse ilgili depoyu bu klasöre klonla. Depo çoğunlukla atonota/corecore, atonota/corecore-web, atonota/metaops ya da atonota/safeboard olur.
5. Deponun AGENTS.md ve CLAUDE.md dosyalarını oku ve uygula.
6. Yeni dal aç. Dal adı "tq/{dal}-" ile başlasın.
7. Önce düşen testi yaz. Sonra kodu yaz. Testleri çalıştır.
8. Commit at. --no-verify kullanma. Yazar korumasını ve core.hooksPath ayarını değiştirme.
9. Dalı gönder ve main dalına tek bir PR aç. PR açıklamasına görev kimliğini, testleri ve her komutun sonucunu yaz.
10. PR'ı birleştirme. gh pr merge komutunu çalıştırma. main dalına push etme. PR'ı ProPR inceler ve birleştirir.
11. GitHub'da yeni iş kaydı açma. İkinci bir PR açma.
12. Sunucuya bağlanma ve dağıtım yapma. Zamanlanmış iş kurma.
13. İş bitince son satıra "TQ_SONUC: PR <PR adresi>" yaz.
14. Görev bir engel yüzünden bitemezse yarım değişikliği geri al. Son satıra "PROPR_BLOCKED: <engel ve gereken şey>" yaz.
"""


def istem_yaz(gorev):
    return ISTEM.format(
        kimlik=gorev["kimlik"],
        baslik=gorev["baslik"],
        aciklama=gorev.get("aciklama") or "(açıklama yok)",
        dal=gorev["kimlik"].lower(),
    )
