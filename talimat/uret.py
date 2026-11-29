#!/usr/bin/env python3
"""Ajan talimat dosyalarını şablondan ve rol değişkenlerinden üretir.

Betik yalnız Python standart kütüphanesini kullanır.
Betik canlı talimat klasörüne hiç yazmaz. Canlı dosyaları yalnız fark raporu için okur.

Kullanım:
  python3 -I -B talimat/uret.py --yerel <yerel.json> [--cikti <klasör>] [--fark <rapor.md>]
"""
import argparse
import difflib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SABLON = os.path.join(ROOT, "sablon")
ROLLER = os.path.join(ROOT, "roller")
VARSAYILAN_CIKTI = os.path.join(ROOT, "cikti")
DEGISKEN = re.compile(r"\{\{([A-Z_]+)\}\}")
AYRAC = "\n\n"


class UretimHatasi(Exception):
    """Üretim güvenle yapılamıyorsa bu hata yükselir."""


def oku(yol):
    with open(yol, encoding="utf-8") as fh:
        return fh.read()


def yerel_oku(yol):
    with open(yol, encoding="utf-8") as fh:
        yerel = json.load(fh)
    for alan in ("degiskenler", "canli_dizin", "ajanlar"):
        if alan not in yerel:
            raise UretimHatasi(f"{yol}: '{alan}' alanı yok")
    return yerel


def rolleri_oku():
    roller = []
    for ad in sorted(os.listdir(ROLLER)):
        if ad.endswith(".json"):
            with open(os.path.join(ROLLER, ad), encoding="utf-8") as fh:
                rol = json.load(fh)
            if rol.get("anahtar") + ".json" != ad:
                raise UretimHatasi(f"{ad}: anahtar dosya adıyla aynı değil")
            roller.append(rol)
    return roller


def bolum_yolu(rol, bolum):
    if "rol" in bolum:
        return os.path.join(ROLLER, rol["anahtar"], bolum["rol"] + ".md")
    ad = bolum["ortak"]
    if "bicim" in bolum:
        ad += "." + bolum["bicim"]
    return os.path.join(SABLON, ad + ".md")


def ek_yolu(bolum):
    return os.path.join(SABLON, f"{bolum['ortak']}.ek.{bolum['ek']}.md")


def doldur(metin, degerler):
    def yerlestir(eslesme):
        ad = eslesme.group(1)
        if ad not in degerler:
            raise UretimHatasi(f"doldurulmamış değişken: {{{{{ad}}}}}")
        return degerler[ad]

    sonuc = DEGISKEN.sub(yerlestir, metin)
    if "{{" in sonuc or "}}" in sonuc:
        raise UretimHatasi("metinde çözülemeyen '{{' ya da '}}' kaldı")
    return sonuc


def parca(yol):
    return oku(yol).rstrip("\n")


def giris_metni(rol):
    giris = rol["giris"]
    if "dosya" in giris:
        return parca(os.path.join(ROLLER, rol["anahtar"], giris["dosya"]))
    metin = parca(os.path.join(SABLON, f"giris.{giris['bicim']}.md"))
    bagli = giris.get("bagli_ajanlar")
    if bagli:
        metin += AYRAC + parca(os.path.join(SABLON, "giris.bagli-ajanlar.md"))
        metin += AYRAC + "\n".join(f"- {ad}" for ad in bagli)
    return metin


def rol_degerleri(rol, yerel):
    degerler = dict(yerel["degiskenler"])
    degerler["AD"] = rol["ad"]
    if rol.get("takim"):
        degerler["TAKIM"] = rol["takim"]
    giris = rol["giris"]
    for alan, degisken in (("unvan", "UNVAN"), ("yonetici", "YONETICI")):
        if alan in giris:
            degerler[degisken] = giris[alan]
    return degerler


def dosya_metni(rol, yerel):
    parcalar = [giris_metni(rol)]
    for bolum in rol["bolumler"]:
        metin = parca(bolum_yolu(rol, bolum))
        if "ek" in bolum:
            # Ek, ortak metne tek satır sonuyla bağlanır.
            # Ek dosyası boş satırla başlıyorsa arada bir boş satır kalır.
            metin += "\n" + parca(ek_yolu(bolum))
        parcalar.append(metin)
    return doldur(AYRAC.join(parcalar) + "\n", rol_degerleri(rol, yerel))


def _icinde(yol, kok):
    yol, kok = os.path.realpath(yol), os.path.realpath(kok)
    return yol == kok or yol.startswith(kok.rstrip(os.sep) + os.sep)


def cikti_denetle(yerel, cikti):
    canli = yerel["canli_dizin"]
    if _icinde(cikti, canli) or _icinde(canli, cikti):
        raise UretimHatasi(f"çıktı klasörü canlı klasörle çakışıyor: {cikti}")


def uret(yerel, cikti):
    """Bütün dosyaları üretir. Önce hepsini hazırlar, sonra yazar."""
    cikti_denetle(yerel, cikti)
    hazir = [(rol["anahtar"], dosya_metni(rol, yerel)) for rol in rolleri_oku()]
    yazilan = []
    for anahtar, metin in hazir:
        klasor = os.path.join(cikti, anahtar)
        os.makedirs(klasor, exist_ok=True)
        yol = os.path.join(klasor, "AGENTS.md")
        with open(yol, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(metin)
        yazilan.append(yol)
    return yazilan


def fark_raporu(yerel, cikti, anahtarlar=None):
    """Üretilen dosyaları canlı dosyalarla karşılaştırır. Canlı dosyayı yalnız okur."""
    if anahtarlar is None:
        anahtarlar = [rol["anahtar"] for rol in rolleri_oku()]
    sayilar = {"aynı": 0, "farklı": 0, "eksik": 0}
    ozet, ayrinti = [], []
    for anahtar in anahtarlar:
        uretilen = os.path.join(cikti, anahtar, "AGENTS.md")
        kimlik = yerel["ajanlar"].get(anahtar)
        canli = os.path.join(yerel["canli_dizin"], kimlik or "", "instructions", "AGENTS.md")
        if not kimlik or not os.path.isfile(canli) or not os.path.isfile(uretilen):
            sayilar["eksik"] += 1
            ozet.append(f"- {anahtar}: eksik")
            continue
        yeni, eski = oku(uretilen), oku(canli)
        if yeni == eski:
            sayilar["aynı"] += 1
            ozet.append(f"- {anahtar}: aynı")
            continue
        sayilar["farklı"] += 1
        ozet.append(f"- {anahtar}: farklı")
        fark = difflib.unified_diff(
            eski.splitlines(), yeni.splitlines(),
            fromfile=f"canli/{anahtar}", tofile=f"cikti/{anahtar}", lineterm="",
        )
        ayrinti += ["", f"### {anahtar}", "", "```diff", *fark, "```"]
    satirlar = [
        "# Talimat fark raporu",
        "",
        f"Dosya sayısı: {len(anahtarlar)}. Aynı: {sayilar['aynı']}. "
        f"Farklı: {sayilar['farklı']}. Eksik: {sayilar['eksik']}.",
        "",
        *ozet,
    ]
    if ayrinti:
        satirlar += ["", "## Farklar", *ayrinti]
    return "\n".join(satirlar) + "\n", sayilar


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--yerel", required=True, help="yerel değerlerin JSON dosyası (depo dışında)")
    p.add_argument("--cikti", default=VARSAYILAN_CIKTI, help="çıktı klasörü")
    p.add_argument("--fark", help="fark raporunun yazılacağı dosya; '-' ekrana yazar")
    a = p.parse_args(argv)
    try:
        yerel = yerel_oku(a.yerel)
        yazilan = uret(yerel, a.cikti)
        print(f"{len(yazilan)} dosya üretildi: {a.cikti}")
        if a.fark:
            if a.fark != "-":
                cikti_denetle(yerel, a.fark)
            rapor, sayilar = fark_raporu(yerel, a.cikti)
            if a.fark == "-":
                sys.stdout.write(rapor)
            else:
                with open(a.fark, "w", encoding="utf-8") as fh:
                    fh.write(rapor)
            print(f"fark raporu: aynı {sayilar['aynı']}, farklı {sayilar['farklı']}, eksik {sayilar['eksik']}")
    except UretimHatasi as hata:
        print(f"HATA: {hata}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
