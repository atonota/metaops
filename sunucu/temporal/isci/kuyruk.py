"""Pure helpers for the Agentix task queue: task selection, prompt, result parsing.

No Temporal import here, so the workflow sandbox and the tests can load it.
"""

import urun
import re

# The project owner decided on 25 December 2026: every allowed account works
# in every project on both Temporal servers. 01 and codex-01 stay banned.
AGY_MODELLERI = {"agy-opus": "claude-opus-5-5-high", "agy-gemini": "gemini-4-carbon-high"}
IDPASS_CODEX = "codex-02"
IDPASS_AGY = "agy-gemini-2"
IZINLI_HESAPLAR = ("02", "03", "04", "05", "06", "07") + tuple(AGY_MODELLERI) + (IDPASS_AGY, IDPASS_CODEX)
IDPASS_HESAPLARI = ("02", "03", "04", "07", "agy-gemini", IDPASS_CODEX)
SONUC_RE = re.compile(r"^\s*TQ_SONUC:\s*(BOL|PR|GEREKSIZ|KAPSAM_DISI|YEREL)\s*(.*)$", re.M)
SONUC_TURU = {"BOL": "bol", "YEREL": "yerel", "PR": "pr", "GEREKSIZ": "gereksiz", "KAPSAM_DISI": "kapsam_disi"}
ENGEL_RE = re.compile(r"^\s*PROPR_BLOCKED:\s*(.*)$", re.M)
LIMIT_RE = re.compile(
    r"hit your (?:[\w-]+ ){0,3}limit|usage limit reached|out of (?:extra )?usage|limit reached|"
    r"resource[_ ]exhausted|quota (?:exceeded|reached)",
    re.I,
)
AUTH_RE = re.compile(
    r"failed to authenticate|invalid api key|not logged in|please run /login|"
    r"can.t use your claude subscription", re.I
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


def agy_modeli(hesap):
    """Model name for an Antigravity slot, None for a Claude account."""
    return AGY_MODELLERI.get("agy-gemini" if hesap == IDPASS_AGY else hesap)


def plane_hesaplari(proje, secim):
    if secim is None and proje == "idpass":
        return list(IDPASS_HESAPLARI)
    if not secim:
        raise ValueError("Bu proje için hesap seçin.")
    hesaplar = secim.split(",")
    if len(set(hesaplar)) != len(hesaplar):
        raise ValueError("Aynı hesabı yalnızca bir kez seçin.")
    return hesaplari_dogrula(hesaplar, proje)


def hesaplari_dogrula(hesaplar, proje=None):
    """Reject accounts outside the allowed list. The list is the same for every project."""
    for h in hesaplar:
        if h not in IZINLI_HESAPLAR:
            raise ValueError("izinsiz hesap: %s" % h)
    return list(hesaplar)


def istem_yaz(gorev):
    return urun.istem(gorev)
