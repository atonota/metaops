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
    s = alt.add_parser("bitir", help="Kuyruğu hemen sonlandırır")
    s.add_argument("--neden", default="elle sonlandırıldı")
    a = p.parse_args(argv)
    if a.komut == "hazirla":
        return hazirla(a)
    if a.komut in ("duraklat", "devam", "durdur"):
        return asyncio.run(sinyal(a))
    islev = {"baslat": baslat, "durum": durum, "bitir": bitir, "hesap-ekle": hesap, "hesap-cikar": hesap}
    return asyncio.run(islev[a.komut](a))


if __name__ == "__main__":
    main()
