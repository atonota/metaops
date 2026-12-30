"""Build daily Plane balances from one read-only snapshot in Türkiye time."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KAPALI = {"Done", "Cancelled"}
URUNLER = {"CC": "corecore", "ID": "idpass", "CW": "corecore-web"}


def donemler(eklenen, ilk, gecis, bitti=None):
    """Open intervals include their start and exclude the first closed day."""
    if bitti and not gecis and ilk == "Done" and bitti > eklenen:
        ilk, gecis = "Todo", [[bitti, "Done"]]
    basla = None
    son = None
    araliklar = []
    biten, acilan, iptal = set(), set(), set()
    for gun, durum in [(eklenen, ilk), *gecis]:
        if durum == son:
            continue
        if durum in KAPALI:
            (biten if durum == "Done" else iptal).add(gun)
            if basla and basla < gun:
                araliklar.append([basla, gun])
            basla = None
        elif son is None or son in KAPALI:
            if son:
                acilan.add(gun)
            basla = gun
        son = durum
    if basla:
        araliklar.append([basla, None])
    return {
        "araliklar": araliklar,
        "acilan": sorted(acilan),
        "iptal": sorted(iptal),
        "biten": sorted(biten),
        "kapali": son in KAPALI,
    }


def oku(yol, simdi):
    """Never turn a broken or partial export into zero tasks."""
    try:
        veri = json.loads(Path(yol).read_text(encoding="utf-8"))
        an = datetime.fromisoformat(veri["an"])
        if an > simdi + timedelta(minutes=1) or not veri["isler"]:
            return None
        gorulen = set()
        for i in veri["isler"]:
            kod = i["kimlik"]
            if (
                not isinstance(kod, str)
                or not kod.startswith(("CC-", "CW-", "ID-"))
                or kod in gorulen
            ):
                return None
            if not isinstance(i["arsiv"], bool) or not isinstance(i["yayin"], str):
                return None
            if not isinstance(i["ilk"], str) or not isinstance(i["gecis"], list):
                return None
            if "baslik" in i:
                if not isinstance(i["baslik"], str) or not isinstance(i["asama"], str):
                    return None
                if i["bitis_ani"] is not None:
                    bitis = datetime.fromisoformat(i["bitis_ani"])
                    if bitis.tzinfo is None or bitis.date().isoformat() != i["bitti"]:
                        return None
            gorulen.add(kod)
            once = date.fromisoformat(i["eklenen"])
            son_gun = an.astimezone(simdi.tzinfo).date()
            if i.get("bitti") and not once <= date.fromisoformat(i["bitti"]) <= son_gun:
                return None
            durum = i["ilk"]
            for gun, durum in i["gecis"]:
                tarih = date.fromisoformat(gun)
                if tarih < once or not isinstance(durum, str):
                    return None
                once = tarih
            if once > son_gun or i["durum"] != durum:
                return None
        if any("baslik" in i for i in veri["isler"]) and not ayrintilar(veri):
            return None
        return veri
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        return None


def ayrintilar(veri):
    """Match the non-archived Plane API rows. Never treat a missing project as empty."""
    if not veri:
        return None
    sonuc = {ad: {} for ad in URUNLER.values()}
    bulunan = set()
    for i in veri["isler"]:
        kod = i["kimlik"]
        ad = URUNLER.get(kod.partition("-")[0])
        if not ad or "baslik" not in i:
            return None
        bulunan.add(ad)
        if i["arsiv"]:
            continue
        islem = {"baslik": i["baslik"], "durum": i["durum"], "bitti": i["bitis_ani"]}
        if ad == "idpass" and i["yayin"]:
            islem["yayin"] = i["yayin"]
        else:
            islem["asama"] = i["asama"]
        sonuc[ad][kod] = islem
    return sonuc if bulunan == sonuc.keys() else None


def eski_mi(veri, simdi):
    an = datetime.fromisoformat(veri["an"]).astimezone(simdi.tzinfo)
    return simdi - an > timedelta(minutes=4) or an.date() < simdi.date()


def _kuyruklar(proje):
    kuyruk = proje.get("kuyruk") or {}
    sonuc = {}
    for no, q in enumerate(kuyruk.get("sunucular") or [kuyruk], 1):
        for kod in (q.get("durum") or {}).get("calisan") or []:
            sonuc[kod] = f"Kuyruk {no}"
    return sonuc


def _sureler(kayit):
    if not isinstance(kayit, dict):
        return None
    degerler = {}
    for anahtar in ("kodlama_sn", "test_bekleme_sn"):
        sn = kayit.get(anahtar)
        if type(sn) is int and 0 <= sn <= 2**53 - 1:
            degerler[anahtar] = sn
    if kayit.get("asama") in (
        "kodlama",
        "test",
        "duzeltme",
        "birlesme",
        "tamam",
        "engel",
    ):
        degerler["asama"] = kayit["asama"]
    return degerler or None


def birlestir(ozet, veri, simdi, seviyeler):
    """Use Plane identity, not the release label, PR number or title."""
    an = datetime.fromisoformat(veri["an"]).astimezone(simdi.tzinfo)
    projeler = {}
    gorevler = {}
    kuyruklar = {}
    for p in ozet["projeler"]:
        projeler[p["ad"]] = p
        kuyruklar[p["ad"]] = _kuyruklar(p)
        gorevler.update((g["kimlik"], g) for g in p["gorevler"])
        gorevler.update((g["plane_kimlik"], g) for g in p.get("yayin", []))
    satirlar = []
    for i in veri["isler"]:
        kod = i["kimlik"]
        ad = URUNLER.get(kod.partition("-")[0])
        if ad not in projeler:
            continue
        g = gorevler.get(kod, {})
        seviye = g.get("asama") or ""
        baslik = g.get("baslik") or i.get("baslik") or kod
        if i["arsiv"]:
            baslik = i.get("baslik") or baslik
            seviye = i.get("asama") or seviye
        durum = g.get("durum") or "bilinmiyor"
        if i["durum"] == "Cancelled" and durum != "ana_dal":
            durum = "iptal"
        elif i["arsiv"] and i.get("yayin") and i["durum"] == "Done":
            durum = "kabul"
        elif i["arsiv"] and not i.get("yayin"):
            durum = "ana_dal"
        satirlar.append(
            dict(
                kimlik=kod,
                proje=ad,
                baslik=baslik,
                asama=seviye,
                seviye=seviyeler.get(seviye, seviyeler[""])[0],
                durum=durum,
                hesap=g.get("hesap") or "",
                kuyruk=kuyruklar[ad].get(kod, ""),
                pr_url=g.get("pr_url") or "",
                pr_kod=g.get("pr_kod") or "",
                plane_durum=i["durum"],
                eklenen=i["eklenen"],
                arsiv=i["arsiv"],
                yayin=i["yayin"],
                sureler=_sureler(g.get("sureler")),
                basladi=g.get("basladi"),
                **donemler(i["eklenen"], i["ilk"], i["gecis"], i.get("bitti")),
            )
        )
    if not satirlar:
        return None
    uyari = ""
    eski = eski_mi(veri, simdi)
    if eski:
        uyari = f"Takvim güncellenemedi. Son kayıt saat {an:%H:%M} itibarıyla geçerli."
    elif any(not p.get("plane_okundu") for p in projeler.values()):
        uyari = (
            "Bazı görevlerin ayrıntıları eksik. Takvim son Plane kaydını gösteriyor."
        )
    return {
        "bugun": simdi.date().isoformat(),
        "son_gun": an.date().isoformat(),
        "eski": eski,
        "olcum": an.isoformat(),
        "gorevler": satirlar,
        "eksik": bool(uyari),
        "uyari": uyari,
    }


if __name__ == "__main__":
    import sys

    # The exporter validates with the very same contract before replacing a good file.
    if not oku(sys.argv[1], datetime.now(timezone(timedelta(hours=3)))):
        sys.exit("Görev geçmişi tutarsız. Son geçerli kayıt korundu.")
