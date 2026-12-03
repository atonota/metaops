#!/usr/bin/env python3
"""Devir aracı: işi K-3 ve K-4 kurallarını denetleyerek başka ajana verir.

Kurallar AJA-6250 kaydındadır. Araç AJA-6262 işinde yazıldı.

Kullanım:
  python3 -I devir.py AJA-1234 --kime <ajan-id> --yorum dosya.md
  python3 -I devir.py olc [--json]

Araç Paperclip API'sini ajanın kendi anahtarıyla okur.
Adres ve anahtar şu ortam değişkenlerinden gelir:
  PAPERCLIP_API_URL     Örneğin http://127.0.0.1:3100
  PAPERCLIP_API_KEY     Ajanın anahtarı.
  PAPERCLIP_COMPANY_ID  Yalnız "olc" komutu kullanır.
  PAPERCLIP_RUN_ID      Varsa devir isteğine eklenir.

Araç devir kayıtlarını yalnız okur. Kural çiğnenmiyorsa tek bir PATCH gönderir.
Eşikler yalnız esikler.json dosyasındadır.

Çıkış kodları: 0 devir yapıldı ya da ölçüm bitti, 1 kural devri reddetti, 2 hata.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

ISARET = "devir-araci: v1"
VARSAYILAN_ESIKLER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esikler.json")
ESIK_ALANLARI = ("pencere_saat", "devir_tavani", "geri_donus_siniri")
ISTEK_SURESI = 30
OLC_LISTE_SINIRI = 1000

CIKIS_TAMAM = 0
CIKIS_RET = 1
CIKIS_HATA = 2


class DevirHatasi(Exception):
    pass


# --- Ayar ---------------------------------------------------------------


def esikleri_oku(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            esik = json.load(f)
    except (OSError, ValueError) as hata:
        raise DevirHatasi("Eşik dosyası okunamadı: %s (%s)" % (yol, hata))
    for alan in ESIK_ALANLARI:
        deger = esik.get(alan)
        if type(deger) is not int or deger < 1:
            raise DevirHatasi("Eşik dosyasında '%s' alanı pozitif tam sayı olmalı: %s" % (alan, yol))
    return esik


# --- Paperclip istemcisi --------------------------------------------------


class Paperclip:
    def __init__(self):
        adres = os.environ.get("PAPERCLIP_API_URL")
        anahtar = os.environ.get("PAPERCLIP_API_KEY")
        if not adres or not anahtar:
            raise DevirHatasi("PAPERCLIP_API_URL ve PAPERCLIP_API_KEY tanımlı olmalı.")
        self.adres = adres.rstrip("/")
        if self.adres.endswith("/api"):
            self.adres = self.adres[: -len("/api")]
        self.anahtar = anahtar
        self.run_id = os.environ.get("PAPERCLIP_RUN_ID")

    def istek(self, yontem, yol, govde=None):
        veri = None if govde is None else json.dumps(govde).encode("utf-8")
        istek = urllib.request.Request(self.adres + yol, data=veri, method=yontem)
        istek.add_header("Authorization", "Bearer " + self.anahtar)
        istek.add_header("Accept", "application/json")
        if veri is not None:
            istek.add_header("Content-Type", "application/json")
        if self.run_id and yontem != "GET":
            istek.add_header("X-Paperclip-Run-Id", self.run_id)
        try:
            with urllib.request.urlopen(istek, timeout=ISTEK_SURESI) as yanit:
                ham = yanit.read()
        except urllib.error.HTTPError as hata:
            ayrinti = hata.read()[:300].decode("utf-8", "replace")
            raise DevirHatasi("%s %s isteği %s döndü: %s" % (yontem, yol, hata.code, ayrinti))
        except (urllib.error.URLError, OSError) as hata:
            raise DevirHatasi("%s %s isteği gönderilemedi: %s" % (yontem, yol, hata))
        if not ham:
            return None
        try:
            return json.loads(ham)
        except ValueError:
            raise DevirHatasi("%s %s yanıtı JSON değil." % (yontem, yol))

    def oku(self, yol, **sorgu):
        if sorgu:
            yol += "?" + urllib.parse.urlencode(sorgu)
        return self.istek("GET", yol)


def q(deger):
    return urllib.parse.quote(str(deger), safe="")


def ajan_adlari(api, sirket):
    """Ajan kimliğinden ada eşlem. Liste okunamazsa kimlik kullanılır."""
    try:
        liste = api.oku("/api/companies/%s/agents" % q(sirket))
    except DevirHatasi:
        return {}
    if isinstance(liste, dict):
        liste = liste.get("items") or liste.get("agents") or []
    return {a.get("id"): a.get("name") for a in liste or [] if isinstance(a, dict)}


def ad(adlar, kimlik):
    if kimlik is None:
        return "sahipsiz"
    return adlar.get(kimlik) or kimlik


# --- Devir kayıtları ------------------------------------------------------


def zaman_coz(metin):
    if not isinstance(metin, str) or not metin:
        return None
    metin = metin.strip().replace("Z", "+00:00")
    if "." in metin:
        bas, kalan = metin.split(".", 1)
        kesir = ""
        while kalan and kalan[0].isdigit():
            kesir, kalan = kesir + kalan[0], kalan[1:]
        metin = bas + "." + (kesir + "000000")[:6] + kalan
    try:
        an = datetime.fromisoformat(metin)
    except ValueError:
        return None
    if an.tzinfo is None:
        an = an.replace(tzinfo=timezone.utc)
    return an


def devirler(olaylar, baslangic=None):
    """Sahip değişimlerini sıralar. Başlangıç verilirse eski kayıtları dışarıda bırakır."""
    sonuc = []
    for olay in olaylar or []:
        if not isinstance(olay, dict) or olay.get("action") != "issue.updated":
            continue
        degisim = ((olay.get("details") or {}).get("changes") or {}).get("assigneeAgentId")
        if not isinstance(degisim, dict):
            continue
        kimden, kime = degisim.get("from"), degisim.get("to")
        an = zaman_coz(olay.get("createdAt"))
        if kimden == kime or an is None or (baslangic is not None and an < baslangic):
            continue
        sonuc.append({
            "kimden": kimden,
            "kime": kime,
            "an": an,
            "aktor_turu": olay.get("actorType"),
            "aktor": olay.get("actorId"),
            "run": olay.get("runId"),
        })
    sonuc.sort(key=lambda d: d["an"])
    return sonuc


def is_etkinligi(api, issue_id):
    olaylar = api.oku("/api/issues/%s/activity" % q(issue_id))
    if isinstance(olaylar, dict):
        olaylar = olaylar.get("items") or []
    return olaylar


# --- Devir kuralları -----------------------------------------------------------


def kurallari_denetle(gecmis, kimden, kime, esik, adlar):
    """Çiğnenen her kural için bir ret mesajı döndürür."""
    retler = []
    saat = esik["pencere_saat"]
    cift = {kimden, kime}
    cift_devirleri = [d for d in gecmis if {d["kimden"], d["kime"]} == cift]
    geri_yon_var = any(d["kimden"] == kime and d["kime"] == kimden for d in cift_devirleri)
    if geri_yon_var and len(cift_devirleri) >= esik["geri_donus_siniri"]:
        retler.append(
            "K-3: bu iş son %d saatte %s ile %s arasında zaten döndü.\n"
            "Neden: iki ajan arasında %d devir var. Bu devir %d. dönüş olurdu.\n"
            "Sonraki adım: işi devretmeyin. Scrum Master'ı yorumda anın. "
            "Scrum Master işe tek bir sahip seçer."
            % (saat, ad(adlar, kimden), ad(adlar, kime), len(cift_devirleri), len(cift_devirleri))
        )
    if len(gecmis) >= esik["devir_tavani"]:
        retler.append(
            "K-4: bu iş son %d saatte %d kez el değiştirdi.\n"
            "Neden: devir tavanı %d. İş tavana ulaştı.\n"
            "Sonraki adım: iş sizde kalır. Scrum Master'ı yorumda anın. "
            "Birden çok rol gerekiyorsa Scrum Master işi alt işlere böler."
            % (saat, len(gecmis), esik["devir_tavani"])
        )
    return retler


def is_yorumlari(api, issue_id):
    yorumlar = api.oku("/api/issues/%s/comments" % q(issue_id))
    if isinstance(yorumlar, dict):
        yorumlar = yorumlar.get("items")
    return yorumlar if isinstance(yorumlar, list) else []


def devir_notunu_denetle(yorumlar, kimden, son_devir=None):
    for yorum in yorumlar:
        if not isinstance(yorum, dict) or not kimden or yorum.get("authorAgentId") != kimden:
            continue
        if son_devir is not None:
            yorum_ani = zaman_coz(yorum.get("createdAt"))
            if yorum_ani is None or yorum_ani <= son_devir:
                continue
        metin = yorum.get("body")
        if isinstance(metin, str) and metin.partition("\n")[0].rstrip() == "### Devir notu":
            return []
    return [
        "D-1 uyarısı. İşi bırakan ajanın devir notu eksik.\n"
        "İşi bırakan ajan, yoruma “### Devir notu” başlığıyla başlasın.\n"
        "Notta şu beş bilgi yer alsın.\n"
        "- Biten adımlar\n"
        "- Kalan adımlar\n"
        "- Dal ve commit\n"
        "- Test sonucu\n"
        "- Sıradaki tek adım"
    ]


def yorumu_hazirla(yol):
    try:
        with open(yol, encoding="utf-8") as f:
            metin = f.read()
    except OSError as hata:
        raise DevirHatasi("Yorum dosyası okunamadı: %s (%s)" % (yol, hata))
    metin = metin.rstrip()
    if not metin:
        raise DevirHatasi("Yorum dosyası boş: %s" % yol)
    satirlar = metin.splitlines()
    if satirlar[-1].strip() == ISARET:
        return metin + "\n"
    return metin + "\n\n" + ISARET + "\n"


def devret(args, esik):
    yorum = yorumu_hazirla(args.yorum)
    api = Paperclip()
    is_kaydi = api.oku("/api/issues/%s" % q(args.is_no))
    if not isinstance(is_kaydi, dict) or not is_kaydi.get("id"):
        raise DevirHatasi("İş bulunamadı: %s" % args.is_no)
    kimden = is_kaydi.get("assigneeAgentId")
    if kimden == args.kime:
        raise DevirHatasi("İş zaten bu ajanda: %s" % args.kime)
    adlar = ajan_adlari(api, is_kaydi.get("companyId"))
    baslangic = datetime.now(timezone.utc) - timedelta(hours=esik["pencere_saat"])
    tum_devirler = devirler(is_etkinligi(api, is_kaydi["id"]))
    gecmis = [devir for devir in tum_devirler if devir["an"] >= baslangic]
    son_devir = next(
        (devir["an"] for devir in reversed(tum_devirler) if devir["kime"] == kimden),
        None,
    )
    retler = kurallari_denetle(gecmis, kimden, args.kime, esik, adlar)
    retler.extend(devir_notunu_denetle(is_yorumlari(api, is_kaydi["id"]), kimden, son_devir))
    etiket = is_kaydi.get("identifier") or args.is_no
    if retler:
        print("Devir reddedildi: %s" % etiket)
        for ret in retler:
            print("\n" + ret)
        return CIKIS_RET
    api.istek("PATCH", "/api/issues/%s" % q(is_kaydi["id"]), {
        "assigneeAgentId": args.kime,
        "comment": yorum,
    })
    print("Devir yapıldı: %s, %s -> %s" % (etiket, ad(adlar, kimden), ad(adlar, args.kime)))
    return CIKIS_TAMAM


# --- Ölçüm ----------------------------------------------------------------


def son_satir(metin):
    satirlar = [s.strip() for s in (metin or "").splitlines() if s.strip()]
    return satirlar[-1] if satirlar else ""


def aracli_runlar(api, issue_id):
    runlar = set()
    for yorum in is_yorumlari(api, issue_id):
        if not isinstance(yorum, dict) or son_satir(yorum.get("body")) != ISARET:
            continue
        for alan in ("createdByRunId", "derivedCreatedByRunId"):
            if yorum.get(alan):
                runlar.add(yorum[alan])
    return runlar


def olc(args, esik):
    sirket = args.sirket or os.environ.get("PAPERCLIP_COMPANY_ID")
    if not sirket:
        raise DevirHatasi("Şirket kimliği yok. --sirket verin ya da PAPERCLIP_COMPANY_ID tanımlayın.")
    api = Paperclip()
    adlar = ajan_adlari(api, sirket)
    baslangic = datetime.now(timezone.utc) - timedelta(hours=esik["pencere_saat"])
    isler = api.oku(
        "/api/companies/%s/issues" % q(sirket),
        updatedSince=baslangic.strftime("%Y-%m-%dT%H:%M:%SZ"),
        limit=OLC_LISTE_SINIRI,
    )
    if isinstance(isler, dict):
        isler = isler.get("items") or []
    isler = isler or []
    liste_sinirda = len(isler) >= OLC_LISTE_SINIRI
    ozet = {"pencere_saat": esik["pencere_saat"], "devir_sayisi": 0, "aracli": 0,
            "kullanici_devri": 0, "aracsiz": [], "liste_sinirda": liste_sinirda}
    for is_kaydi in isler:
        guncel = zaman_coz(is_kaydi.get("updatedAt"))
        if guncel is not None and guncel < baslangic:
            continue
        gecmis = devirler(is_etkinligi(api, is_kaydi["id"]), baslangic)
        ajan_devirleri = [d for d in gecmis if d["aktor_turu"] == "agent"]
        ozet["kullanici_devri"] += len(gecmis) - len(ajan_devirleri)
        if not ajan_devirleri:
            continue
        runlar = aracli_runlar(api, is_kaydi["id"])
        for d in ajan_devirleri:
            ozet["devir_sayisi"] += 1
            if d["run"] and d["run"] in runlar:
                ozet["aracli"] += 1
                continue
            ozet["aracsiz"].append({
                "is": is_kaydi.get("identifier") or is_kaydi["id"],
                "an": d["an"].strftime("%Y-%m-%d %H:%M"),
                "devreden": ad(adlar, d["aktor"]),
                "kimden": ad(adlar, d["kimden"]),
                "kime": ad(adlar, d["kime"]),
            })
    if args.json:
        print(json.dumps(ozet, ensure_ascii=False, indent=2))
        return CIKIS_TAMAM
    print("Son %d saatte ajan devri: %d. Araçlı: %d. Araçsız: %d."
          % (esik["pencere_saat"], ozet["devir_sayisi"], ozet["aracli"], len(ozet["aracsiz"])))
    if ozet["kullanici_devri"]:
        print("Kullanıcı ya da sistem devri: %d. Bu devirler sayıma girmez." % ozet["kullanici_devri"])
    if liste_sinirda:
        print("Uyarı: iş listesi %d kayıtta kesildi. Sayım eksik olabilir." % OLC_LISTE_SINIRI)
    for d in ozet["aracsiz"]:
        print("araçsız  %s  %s UTC  devreden: %s  (%s -> %s)"
              % (d["is"], d["an"], d["devreden"], d["kimden"], d["kime"]))
    sayac = {}
    for d in ozet["aracsiz"]:
        sayac[d["devreden"]] = sayac.get(d["devreden"], 0) + 1
    if sayac:
        print("\nAraçsız devir yapan ajanlar:")
        for isim, sayi in sorted(sayac.items(), key=lambda x: (-x[1], x[0])):
            print("- %s: %d" % (isim, sayi))
    return CIKIS_TAMAM


# --- Giriş ----------------------------------------------------------------


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "olc":
        ayrac = argparse.ArgumentParser(prog="devir.py olc", description="Son devirleri ölçer.")
        ayrac.add_argument("--json", action="store_true", help="Özeti JSON olarak yaz.")
        ayrac.add_argument("--sirket", help="Şirket kimliği. Varsayılan PAPERCLIP_COMPANY_ID.")
        ayrac.add_argument("--esikler", default=VARSAYILAN_ESIKLER)
        args = ayrac.parse_args(argv[1:])
        is_fn = olc
    else:
        ayrac = argparse.ArgumentParser(prog="devir.py", description="İşi kurallara göre devreder.")
        ayrac.add_argument("is_no", metavar="IS", help="İş numarası, örneğin AJA-1234.")
        ayrac.add_argument("--kime", required=True, help="Yeni sahibin ajan kimliği.")
        ayrac.add_argument("--yorum", required=True, help="Devir yorumunun Markdown dosyası.")
        ayrac.add_argument("--esikler", default=VARSAYILAN_ESIKLER)
        args = ayrac.parse_args(argv)
        is_fn = devret
    try:
        return is_fn(args, esikleri_oku(args.esikler))
    except DevirHatasi as hata:
        print("Hata: %s" % hata, file=sys.stderr)
        return CIKIS_HATA


if __name__ == "__main__":
    sys.exit(main())
