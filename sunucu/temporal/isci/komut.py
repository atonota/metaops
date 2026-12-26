import argparse
import asyncio
import json
import os
import sys

# -I removes the script folder from the import path; add it back.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kuyruk
import urun
import onayli

# A Plane queue is named agentix-plane-<project>. TQ_KUYRUK picks the queue for the other commands.
KUYRUK_KIMLIGI = os.environ.get("TQ_KUYRUK", "agentix-urun-v1")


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
    jobs = urun.hazirla(forms)
    for form in forms:
        onayli.form_dogrula(form)
    seen = onayli.liste_dogrula(jobs)
    if len(seen) != 1:
        for prefix in ("ID-", "CC-"):
            group = {k for k in onayli.PLAN if k.startswith(prefix)}
            if group & seen and not group <= seen:
                raise ValueError(f"Eksik görevler: {sorted(group-seen)}")
    return jobs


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


async def plane_baslat(a):
    import plane_akis
    from isci_calistir import plane_kuyrugu

    import etkinlik

    yayin = a.proje == "idpass" and bool(os.environ.get("TQ_IDPASS_LISTE"))
    options = {}
    if yayin and "TQ_IDPASS_KAPASITE" in os.environ:
        options["kapasite"] = plane_akis.release_capacity(os.environ["TQ_IDPASS_KAPASITE"])
    if getattr(a, "kalici", False):
        # The queue stays open when Plane is empty and looks again on "yenile".
        options["kalici"] = True
    if yayin and not a.hesaplar:
        raise ValueError("Bu sunucu için ayrılan hesapları belirtin.")
    hesaplar = etkinlik.plane_secimi(a.proje, a.hesaplar)
    if yayin:
        import idpass_yayin
        import plane
        project = plane.ortamdan(a.proje)
        for account in hesaplar:
            idpass_yayin.config(project, account)
    c = await _istemci()
    ad = plane_kuyrugu(a.proje)
    h = await c.start_workflow(
        plane_akis.PlaneAkisi.run,
        {"proje": a.proje, "hesaplar": hesaplar, "ardisik_hata_siniri": a.sinir, "yayin": yayin, **options},
        id=ad,
        task_queue=ad,
    )
    print("Plane kuyruğu başladı: %s, hesaplar %s" % (h.id, " ".join(hesaplar)))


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
    if KUYRUK_KIMLIGI == "agentix-plane-idpass" and a.hesap in ("agy-gemini", kuyruk.IDPASS_AGY):
        if a.komut == "hesap-ekle":
            import etkinlik
            etkinlik.plane_secimi("idpass", a.hesap)
        else:
            kuyruk.hesaplari_dogrula([a.hesap], "idpass")
    else:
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
    kimlikler = [k for k,v in d["sonuclar"].items() if k in onayli.PLAN and v.get("tur") == "pr"
                 and urun.pr_adresi(k,v["ayrinti"]) and _kirmizi_mi(v["ayrinti"])]
    if kimlikler:
        await h.signal("ci_duzelt", kimlikler)
    print("Aynı görevde düzeltme", *kimlikler)


async def engel_kaldir(a):
    c = await _istemci()
    h = c.get_workflow_handle(KUYRUK_KIMLIGI)
    d = await h.query("durum")
    keys = [k for k,v in d["sonuclar"].items() if k in onayli.PLAN and v["tur"] in ("engel","hata")
            and (not a.kimlikler or k in a.kimlikler)]
    if keys:
        await h.signal("yeniden_dene", keys)
    print("Aynı kimlikle tekrar", *keys)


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
    s = alt.add_parser("plane-baslat", help="Plane projesinden iş alan kuyruğu başlatır")
    s.add_argument("--proje", required=True, choices=("idpass", "corecore", "corecore-web"))
    s.add_argument("--hesaplar", help="idpass ikinci Antigravity oturumunu doğrularsa altı hesap kullanır.")
    s.add_argument("--kalici", action="store_true", help="Plane boşalınca kuyruk kapanmaz. Yeni iş için yenile sinyali gönderin.")
    s.add_argument("--sinir", type=int, default=5)
    for ad in ("duraklat", "devam", "durdur", "yenile"):
        alt.add_parser(ad)
    for ad in ("hesap-ekle", "hesap-cikar"):
        s = alt.add_parser(ad, help="Çalışan kuyruğa hesap ekler ya da çıkarır")
        s.add_argument("hesap")
    s = alt.add_parser("ci-duzelt", help="Denetimi başarısız olan işi aynı kimlikle tekrar çalıştırır")
    s = alt.add_parser("engel-kaldir", help="Engelde ve hatada kalan görevleri aynı kimlikle yeniden sıraya koyar")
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
    if a.komut in ("duraklat", "devam", "durdur", "yenile"):
        return asyncio.run(sinyal(a))
    islev = {"baslat": baslat, "plane-baslat": plane_baslat, "durum": durum, "bitir": bitir, "hesap-ekle": hesap, "hesap-cikar": hesap,
             "ci-duzelt": ci_duzelt, "engel-kaldir": engel_kaldir}
    return asyncio.run(islev[a.komut](a))


if __name__ == "__main__":
    main()
