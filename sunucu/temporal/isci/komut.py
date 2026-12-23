import argparse
import asyncio
import json
import os
import sys

# -I removes the script folder from the import path; add it back.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kuyruk
import urun

KUYRUK_KIMLIGI = "agentix-urun-v1"


async def _istemci():
    from temporalio.client import Client

    adres = os.environ.get("TQ_TEMPORAL")
    if not adres:
        sys.exit("TQ_TEMPORAL değişkeni gerekli. Örnek: 100.64.0.1:7233")
    return await Client.connect(adres, namespace=os.environ.get("TQ_NAMESPACE", "agentix"))


def oku(a):
    forms = []
    for path in a.gorevler:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
        forms.extend(items if isinstance(items, list) else [items])
    return urun.hazirla(forms)


async def baslat(a):
    import akis
    from isci_calistir import GOREV_KUYRUGU

    gorevler = oku(a)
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
    kirmizi = {u for u in adaylar if any(u.startswith("https://github.com/%s/pull/" % depo) for depo in urun.DEPOLAR.values()) and _kirmizi_mi(u)}
    gorevler = kuyruk.duzeltme_gorevleri(d["sonuclar"], kirmizi, basliklar)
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


async def bitir(a):
    c = await _istemci()
    await c.get_workflow_handle(KUYRUK_KIMLIGI).terminate(reason=a.neden)
    print("Kuyruk sonlandırıldı.")


def main(argv=None):
    p = argparse.ArgumentParser(prog="komut.py")
    alt = p.add_subparsers(dest="komut", required=True)
    s = alt.add_parser("baslat", help="Kuyruğu başlatır")
    s.add_argument("gorevler", nargs="+")
    alt.add_parser("dogrula", help="Ürün görevlerini çevrimdışı denetler").add_argument("gorevler", nargs="+")
    s.add_argument("--hesaplar", default="02")
    s.add_argument("--sinir", type=int, default=5)
    s = alt.add_parser("durum", help="Kuyruğun durumunu yazar")
    s.add_argument("--ayrinti", action="store_true")
    for ad in ("duraklat", "devam", "durdur"):
        alt.add_parser(ad)
    for ad in ("hesap-ekle", "hesap-cikar"):
        s = alt.add_parser(ad, help="Çalışan kuyruğa hesap ekler ya da çıkarır")
        s.add_argument("hesap")
    s = alt.add_parser("ci-duzelt", help="Denetimi düşen ürün PR'ları için düzeltme görevi ekler")
    s.add_argument("--basliklar", help="kimlik ve başlık eşlemesi olan JSON dosyası")
    s = alt.add_parser("engel-kaldir", help="Engelde ve hatada kalan görevleri engel notuyla yeniden sıraya koyar")
    s.add_argument("kimlikler", nargs="*", help="yalnız bu görevler (boşsa hepsi)")
    s = alt.add_parser("bitir", help="Kuyruğu hemen sonlandırır")
    s.add_argument("--neden", default="elle sonlandırıldı")
    a = p.parse_args(argv)
    if a.komut == "dogrula":
        isler = oku(a)
        for g in isler:
            kuyruk.istem_yaz(g)
        for depo in urun.DEPOLAR.values():
            print(depo, sum(g["depo"] == depo for g in isler))
        return
    if a.komut in ("duraklat", "devam", "durdur"):
        return asyncio.run(sinyal(a))
    islev = {"baslat": baslat, "durum": durum, "bitir": bitir, "hesap-ekle": hesap, "hesap-cikar": hesap,
             "ci-duzelt": ci_duzelt, "engel-kaldir": engel_kaldir}
    return asyncio.run(islev[a.komut](a))


if __name__ == "__main__":
    main()
