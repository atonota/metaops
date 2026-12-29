# SPDX-License-Identifier: MIT
"""One-time import of the approved product tasks into Plane.

    python3 -I plane_aktar.py gorevler.json [--sonuclar eski-durum.json]

gorevler.json is the approved task list (305 tasks, checked against onayli.py).
eski-durum.json is the "durum --ayrinti" output of the old queue. Tasks that
ended there with "pr" or "gereksiz" are created as "Done" with the result as a
comment. Every other task is created as "Todo".

The tool creates the two projects, the "Engelli" state and one label per phase
when they are missing. A second run creates nothing twice: an imported task is
found by its id (external_id).

Needs TQ_PLANE_URL and TQ_PLANE_ANAHTAR (path of the key file).
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import onayli
import plane
import urun

TANIMLAR = {
    "idpass": ("IDP", "idpass giriş katmanının ürün görevleri. Kod atonota/idpass deposuna gider."),
    "corecore": ("CC", "corecore SaaS çekirdeğinin ürün görevleri. Kod atonota/corecore deposuna gider."),
}
BITMIS = ("pr", "gereksiz")


def projeyi_hazirla(istek, alan, ad):
    kok = "/api/v1/workspaces/%s/projects/" % alan
    for p in plane._hepsi(istek, kok):
        if p["name"] == ad:
            break
    else:
        kisa, aciklama = TANIMLAR[ad]
        p = istek("POST", kok, {"name": ad, "identifier": kisa, "description": aciklama, "network": 2})
    proje = plane.Proje(istek, alan, p["id"], ad)
    for durum, renk, aciklama in ((plane.ENGELLI, "#dc2626", "Ajan işi bitiremedi. Yorumu okuyun."),
                                  (plane.BIRLESECEK, "#0284c7", "PR açık. Kod henüz ana dalda değil.")):
        if durum not in proje.durumlar():
            istek("POST", proje.yol + "/states/", {"name": durum, "group": "started", "color": renk,
                                                   "description": aciklama})
            proje._durumlar = None
    var = set(proje.etiketler().values())
    for asama in urun.ASAMALAR:
        if asama not in var:
            istek("POST", proje.yol + "/labels/", {"name": asama})
    return proje


def aktar(istek, alan, gorevler, sonuclar, yaz=print):
    onayli.liste_dogrula(gorevler)
    sayac = {}
    for ad, (onek, depo) in plane.URUNLER.items():
        isler = [g for g in gorevler if g["depo"] == depo]
        if not isler:
            continue
        proje = projeyi_hazirla(istek, alan, ad)
        durumlar = proje.durumlar()
        etiket = {v: k for k, v in proje.etiketler().items()}
        var = {i.get("external_id") for i in proje.isler() if i.get("external_source") == plane.KAYNAK}
        yeni = bitmis = 0
        for g in isler:
            if g["kimlik"] in var:
                continue
            sonuc = sonuclar.get(g["kimlik"]) or {}
            bitti = sonuc.get("tur") in BITMIS
            is_ = istek("POST", proje.yol + "/issues/", {
                "name": g["baslik"], "description_html": plane.aciklama_html(g["aciklama"]),
                "priority": g["oncelik"], "labels": [etiket[g["asama"]]] if g["asama"] in etiket else [],
                "state": durumlar[plane.BITTI if bitti else plane.ALINACAK],
                "external_source": plane.KAYNAK, "external_id": g["kimlik"]})
            yeni += 1
            if bitti:
                bitmis += 1
                ayrinti = dict(sonuc)
                ayrinti["ayrinti"] = "Eski kuyrukta bitti (agentix-urun-v1). " + str(sonuc.get("ayrinti", ""))
                if sonuc["tur"] == "pr" and urun.pr_adresi(g["kimlik"], sonuc.get("ayrinti", "")):
                    proje.baglanti(is_["id"], sonuc["ayrinti"], "PR")
                proje.yorum(is_["id"], plane.sonuc_html(ayrinti, sonuc.get("hesap", "?")))
        sayac[ad] = (len(isler), yeni, bitmis)
        yaz("%s: %d görev, %d yeni, %d bitmiş" % (ad, len(isler), yeni, bitmis))
    return sayac


def main(argv=None):
    p = argparse.ArgumentParser(prog="plane_aktar.py")
    p.add_argument("gorevler")
    p.add_argument("--sonuclar")
    a = p.parse_args(argv)
    with open(a.gorevler, encoding="utf-8") as f:
        gorevler = json.load(f)
    sonuclar = {}
    if a.sonuclar:
        with open(a.sonuclar, encoding="utf-8") as f:
            sonuclar = json.load(f).get("sonuclar", {})
    istek = plane.http_istek(os.environ["TQ_PLANE_URL"], plane.anahtar_oku(os.environ["TQ_PLANE_ANAHTAR"]))
    aktar(istek, os.environ.get("TQ_PLANE_ALAN", "agentix"), gorevler, sonuclar)


if __name__ == "__main__":
    main()
