"""Queue commands: hazirla, baslat, durum, duraklat, devam, durdur, bitir, hesap-ekle, hesap-cikar.

Every command except hazirla needs TQ_TEMPORAL.
"""

import argparse
import asyncio
import json
import os
import sys

# -I removes the script folder from the import path; add it back.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kuyruk

KUYRUK_KIMLIGI = "agentix-gorev-kuyrugu"


async def _istemci():
    from temporalio.client import Client

    adres = os.environ.get("TQ_TEMPORAL")
    if not adres:
        sys.exit("TQ_TEMPORAL değişkeni gerekli. Örnek: 100.64.0.1:7233")
    return await Client.connect(adres, namespace=os.environ.get("TQ_NAMESPACE", "agentix"))


def hazirla(a):
    gorevler = kuyruk.gorev_dosyasi_oku(a.dokum, a.proje)
    with open(a.cikti, "w", encoding="utf-8") as f:
        json.dump(gorevler, f, ensure_ascii=False, indent=1)
    print("%d görev yazıldı: %s" % (len(gorevler), a.cikti))


async def baslat(a):
    import akis
    from isci_calistir import GOREV_KUYRUGU

    with open(a.gorevler, encoding="utf-8") as f:
        gorevler = json.load(f)
    hesaplar = kuyruk.hesaplari_dogrula(a.hesaplar.split(","))
    c = await _istemci()
    h = await c.start_workflow(
        akis.KuyrukAkisi.run,
        {"gorevler": gorevler, "hesaplar": hesaplar, "ardisik_hata_siniri": a.sinir},
        id=KUYRUK_KIMLIGI,
        task_queue=GOREV_KUYRUGU,
    )
    print("Kuyruk başladı: %s, %d görev, hesaplar %s" % (h.id, len(gorevler), " ".join(hesaplar)))


async def durum(a):
    c = await _istemci()
    d = await c.get_workflow_handle(KUYRUK_KIMLIGI).query("durum")
    if not a.ayrinti:
        d = {k: v for k, v in d.items() if k != "sonuclar"}
    print(json.dumps(d, ensure_ascii=False, indent=1))


async def sinyal(a):
    c = await _istemci()
    await c.get_workflow_handle(KUYRUK_KIMLIGI).signal(a.komut)
    print("Gönderildi: %s" % a.komut)


async def hesap(a):
    kuyruk.hesaplari_dogrula([a.hesap])
    c = await _istemci()
    sinyal_adi = "hesap_ekle" if a.komut == "hesap-ekle" else "hesap_cikar"
    await c.get_workflow_handle(KUYRUK_KIMLIGI).signal(sinyal_adi, a.hesap)
    print("Gönderildi: %s %s" % (sinyal_adi, a.hesap))


def _kirmizi_mi(url):
    """True when a PR has a failed check other than the SecOps approval gate."""
    import subprocess

    cikti = subprocess.run(
        ["gh", "pr", "view", url, "--json", "state,statusCheckRollup"], capture_output=True, text=True, check=True
    ).stdout
    veri = json.loads(cikti)
    if veri.get("state") != "OPEN":
        return False
    return any(
        c.get("conclusion") == "FAILURE" and c.get("name") != "onay-kapisi" for c in veri.get("statusCheckRollup") or []
    )


async def ci_duzelt(a):
    c = await _istemci()
    h = c.get_workflow_handle(KUYRUK_KIMLIGI)
    d = await h.query("durum")
    basliklar = {}
    if a.basliklar:
        with open(a.basliklar, encoding="utf-8") as f:
            basliklar = json.load(f)
    adaylar = [v["ayrinti"] for v in d["sonuclar"].values() if v.get("tur") == "pr"]
    kirmizi = {u for u in adaylar if u.startswith("https://github.com/%s/pull/" % kuyruk.DEPO) and _kirmizi_mi(u)}
    gorevler = kuyruk.duzeltme_gorevleri(d["sonuclar"], kirmizi, basliklar, depo=kuyruk.DEPO)
    if gorevler:
        await h.signal("gorev_ekle", gorevler)
    print("%d düzeltme görevi eklendi: %s" % (len(gorevler), " ".join(g["kimlik"] for g in gorevler)))


async def engel_kaldir(a):
    c = await _istemci()
    h = c.get_workflow_handle(KUYRUK_KIMLIGI)
    d = await h.query("durum")
    girdiler = kuyruk.yeniden_denenecekler(d["sonuclar"])
    if a.kimlikler:
        istenen = set(a.kimlikler)
        girdiler = [g for g in girdiler if g["kimlik"] in istenen]
    if girdiler:
        await h.signal("yeniden_dene", girdiler)
    print("%d görev yeniden sıraya girdi: %s" % (len(girdiler), " ".join(g["kimlik"] for g in girdiler)))


async def liste_guncelle(a):
    """Keep only tasks classified as corecore backend; add the missing ones at the end."""
    with open(a.siniflar, encoding="utf-8") as f:
        siniflar = json.load(f)
    with open(a.dokum, encoding="utf-8") as f:
        dokum = json.load(f)
    hepsi = []
    for proje in a.proje:
        hepsi += kuyruk.gorev_sec(dokum, None if proje == "yok" else proje, sinif_suz=False)
    hepsi.sort(key=lambda g: kuyruk.ONCELIK_SIRASI.get(g["oncelik"], 9))
    c = await _istemci()
    h = c.get_workflow_handle(KUYRUK_KIMLIGI)
    d = await h.query("durum")
    cikar, ekle = kuyruk.liste_farki(d, hepsi, siniflar)
    print("Çıkacak %d görev: %s" % (len(cikar), " ".join(cikar)))
    print("Eklenecek %d görev: %s" % (len(ekle), " ".join(g["kimlik"] for g in ekle)))
    if a.uygula:
        await h.signal("listeyi_guncelle", {"cikar": cikar, "ekle": ekle})
        print("Kuyruk güncellendi.")


async def bitir(a):
    c = await _istemci()
    await c.get_workflow_handle(KUYRUK_KIMLIGI).terminate(reason=a.neden)
    print("Kuyruk sonlandırıldı.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="komut.py")
    alt = p.add_subparsers(dest="komut", required=True)
    s = alt.add_parser("hazirla", help="Paperclip dökümünden görev listesi yazar")
    s.add_argument("dokum")
    s.add_argument("proje")
    s.add_argument("cikti")
    s = alt.add_parser("baslat", help="Kuyruğu başlatır")
    s.add_argument("gorevler")
    s.add_argument("--hesaplar", default="02,03,04,05")
    s.add_argument("--sinir", type=int, default=5)
    s = alt.add_parser("durum", help="Kuyruğun durumunu yazar")
    s.add_argument("--ayrinti", action="store_true")
    for ad in ("duraklat", "devam", "durdur"):
        alt.add_parser(ad)
    for ad in ("hesap-ekle", "hesap-cikar"):
        s = alt.add_parser(ad, help="Çalışan kuyruğa hesap ekler ya da çıkarır")
        s.add_argument("hesap")
    s = alt.add_parser("ci-duzelt", help="Denetimi düşen corecore PR'ları için düzeltme görevi ekler")
    s.add_argument("--basliklar", help="kimlik ve başlık eşlemesi olan JSON dosyası")
    s = alt.add_parser("engel-kaldir", help="Engelde ve hatada kalan görevleri engel notuyla yeniden sıraya koyar")
    s.add_argument("kimlikler", nargs="*", help="yalnız bu görevler (boşsa hepsi)")
    s = alt.add_parser("liste-guncelle", help="Kuyrukta yalnız backend sayılan görevleri bırakır, eksikleri ekler")
    s.add_argument("dokum")
    s.add_argument("siniflar", help="kimlik: {karar, mvp} eşlemesi olan JSON dosyası")
    s.add_argument("--proje", action="append", required=True, help="proje kimliği; projesiz görevler için 'yok'")
    s.add_argument("--uygula", action="store_true", help="verilmezse yalnız farkı yazar")
    s = alt.add_parser("bitir", help="Kuyruğu hemen sonlandırır")
    s.add_argument("--neden", default="elle sonlandırıldı")
    a = p.parse_args(argv)
    if a.komut == "hazirla":
        return hazirla(a)
    if a.komut in ("duraklat", "devam", "durdur"):
        return asyncio.run(sinyal(a))
    islev = {"baslat": baslat, "durum": durum, "bitir": bitir, "hesap-ekle": hesap, "hesap-cikar": hesap,
             "ci-duzelt": ci_duzelt, "engel-kaldir": engel_kaldir, "liste-guncelle": liste_guncelle}
    return asyncio.run(islev[a.komut](a))


if __name__ == "__main__":
    main()
