"""Workflow tests for the Agentix task queue.

The tests use Temporal's local test server. The real agent activity is
replaced by a fake one with the same name.
"""

import asyncio
import os
import sys
import unittest
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

from temporalio import activity  # noqa: E402
from temporalio.client import WorkflowHandle  # noqa: E402
from temporalio.testing import WorkflowEnvironment  # noqa: E402
from temporalio.worker import Worker  # noqa: E402

import akis  # noqa: E402

KUYRUK = "test-kuyruk"


class SahteAjan:
    """Returns planned results per task; default is a PR."""

    def __init__(self, plan=None, bekle=None):
        self.plan = {k: list(v) for k, v in (plan or {}).items()}
        self.cagrilar = []
        self.gorev_kayit = []
        self.esanli = 0
        self.en_cok_esanli = 0
        self.bekle = bekle

    @activity.defn(name="ajan_calistir")
    async def ajan_calistir(self, gorev, hesap):
        self.cagrilar.append((gorev["kimlik"], hesap))
        self.gorev_kayit.append(dict(gorev))
        self.esanli += 1
        self.en_cok_esanli = max(self.en_cok_esanli, self.esanli)
        try:
            if self.bekle is not None:
                await self.bekle.wait()
            await asyncio.sleep(0.01)
            liste = self.plan.get(gorev["kimlik"])
            if liste:
                return liste.pop(0)
            return {"tur": "pr", "ayrinti": "https://x/pull/" + gorev["kimlik"]}
        finally:
            self.esanli -= 1


def gorevler(n):
    return [{"kimlik": "AJA-%d" % i, "baslik": "İş %d" % i, "aciklama": "", "oncelik": "high"} for i in range(1, n + 1)]


def girdi(n, hesaplar=("02", "03"), sinir=5):
    return {"gorevler": gorevler(n), "hesaplar": list(hesaplar), "ardisik_hata_siniri": sinir}


async def durum_bekle(handle: WorkflowHandle, kosul, deneme=400):
    for _ in range(deneme):
        d = await handle.query(akis.KuyrukAkisi.durum)
        if kosul(d):
            return d
        await asyncio.sleep(0.02)
    raise AssertionError("koşul gelmedi: %r" % (await handle.query(akis.KuyrukAkisi.durum)))


class AkisTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env = await WorkflowEnvironment.start_local()

    async def asyncTearDown(self):
        await self.env.shutdown()

    async def calistir(self, ajan, veri):
        worker = Worker(
            self.env.client, task_queue=KUYRUK, workflows=[akis.KuyrukAkisi], activities=[ajan.ajan_calistir]
        )
        return worker, veri

    async def baslat(self, veri):
        return await self.env.client.start_workflow(
            akis.KuyrukAkisi.run, veri, id="t-" + uuid.uuid4().hex, task_queue=KUYRUK
        )

    async def test_butun_gorevler_biter(self):
        ajan = SahteAjan()
        worker, veri = await self.calistir(ajan, girdi(5))
        async with worker:
            h = await self.baslat(veri)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"]["pr"], 5)
        self.assertEqual(len(ajan.cagrilar), 5)
        self.assertLessEqual(ajan.en_cok_esanli, 2)

    async def test_hesap_ayni_anda_tek_is(self):
        ajan = SahteAjan()
        worker, veri = await self.calistir(ajan, girdi(6, hesaplar=("02", "03", "04")))
        async with worker:
            h = await self.baslat(veri)
            await h.result()
        self.assertEqual({h for _, h in ajan.cagrilar}, {"02", "03", "04"})
        self.assertLessEqual(ajan.en_cok_esanli, 3)

    async def test_kota_dolunca_gorev_geri_doner_ve_kuyruk_durur(self):
        kota = {"tur": "kota", "ayrinti": "limit"}
        ajan = SahteAjan(plan={"AJA-1": [kota], "AJA-2": [kota]})
        worker, veri = await self.calistir(ajan, girdi(3))
        async with worker:
            h = await self.baslat(veri)
            d = await durum_bekle(h, lambda d: d["duraklatma_nedeni"] == "kota")
            self.assertEqual(sorted(d["dolu_hesaplar"]), ["02", "03"])
            self.assertEqual(d["sayilar"].get("pr", 0), 0)
            await h.signal(akis.KuyrukAkisi.devam)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"]["pr"], 3)
        self.assertEqual(sonuc["sonuclar"]["AJA-1"]["tur"], "pr")

    async def test_giris_hatasi_hesabi_kapatir(self):
        giris = {"tur": "giris", "ayrinti": "Failed to authenticate"}
        ajan = SahteAjan(plan={"AJA-1": [giris]})
        worker, veri = await self.calistir(ajan, girdi(3, hesaplar=("02", "03")))
        async with worker:
            h = await self.baslat(veri)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"], {"pr": 3})
        self.assertEqual(len(sonuc["dolu_hesaplar"]), 1)

    async def test_hesap_eklenir_ve_cikarilir(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(6, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            await h.signal(akis.KuyrukAkisi.hesap_ekle, "agy-gemini")
            await durum_bekle(h, lambda d: len(d["calisan"]) == 2)
            await h.signal(akis.KuyrukAkisi.hesap_cikar, "02")
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"], {"pr": 6})
        self.assertEqual(sonuc["hesaplar"], ["agy-gemini"])
        self.assertEqual(sum(1 for _, hs in ajan.cagrilar if hs == "02"), 1)

    async def test_gorev_eklenir_ve_once_yurur(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(3, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            yeni = [{"kimlik": "AJA-9-ci", "baslik": "Düzelt", "aciklama": "", "oncelik": "high"}]
            await h.signal(akis.KuyrukAkisi.gorev_ekle, yeni)
            await durum_bekle(h, lambda d: d["toplam"] == 4)
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"], {"pr": 4})
        self.assertEqual([k for k, _ in ajan.cagrilar][:2], ["AJA-1", "AJA-9-ci"])

    async def test_engelde_kalan_gorev_ayni_kimlikle_yeniden_denenir(self):
        # The owner asked to remove every blocker (22 Aralık 2026). The retry keeps the task id,
        # so the total does not grow and the new result replaces the blocker.
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        veri = girdi(3, hesaplar=("02",))
        veri["sonuclar"] = {"AJA-1": {"tur": "engel", "ayrinti": "PR #5 bekleniyor"}}
        worker, veri = await self.calistir(ajan, veri)
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-2"])
            await h.signal(
                akis.KuyrukAkisi.yeniden_dene,
                [{"kimlik": "AJA-1", "engel": "PR #5 bekleniyor"}, {"kimlik": "AJA-2"}, {"kimlik": "AJA-77"}],
            )
            d = await durum_bekle(h, lambda d: "AJA-1" not in d["sonuclar"])
            self.assertEqual((d["toplam"], d["bekleyen"]), (3, 2))
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["toplam"], 3)
        self.assertEqual(sonuc["sayilar"], {"pr": 3})
        self.assertEqual([k for k, _ in ajan.cagrilar], ["AJA-2", "AJA-1", "AJA-3"])
        tekrar = ajan.gorev_kayit[1]
        self.assertEqual((tekrar["baslik"], tekrar["engel"]), ("İş 1", "PR #5 bekleniyor"))

    async def test_liste_yalniz_istenen_gorevlerle_guncellenir(self):
        # Owner, 22 Aralık 2026: the queue holds only corecore backend tasks.
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(4, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            yeni = [{"kimlik": "AJA-9", "baslik": "Yeni", "aciklama": "", "oncelik": "low"}]
            await h.signal(
                akis.KuyrukAkisi.listeyi_guncelle,
                {"cikar": ["AJA-1", "AJA-3", "AJA-404"], "ekle": yeni + [{"kimlik": "AJA-2", "baslik": "x"}]},
            )
            d = await durum_bekle(h, lambda d: d["toplam"] == 4)
            self.assertEqual((d["bekleyen"], d["cikarilan"]), (3, 1))
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["toplam"], 4)
        self.assertEqual([k for k, _ in ajan.cagrilar], ["AJA-1", "AJA-2", "AJA-4", "AJA-9"])

    async def test_ayni_gorev_iki_kez_eklenmez(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(2, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            await h.signal(akis.KuyrukAkisi.gorev_ekle, [{"kimlik": "AJA-2", "baslik": "", "aciklama": "", "oncelik": ""}])
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["toplam"], 2)

    async def test_bitis_zamani_ve_calisan_ayrintisi(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(2, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            d = await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            self.assertEqual(d["calisan_ayrinti"][0]["kimlik"], "AJA-1")
            self.assertEqual(d["calisan_ayrinti"][0]["hesap"], "02")
            self.assertRegex(d["calisan_ayrinti"][0]["basladi"], r"^\d{4}-\d{2}-\d{2}T")
            kapi.set()
            sonuc = await h.result()
        self.assertRegex(sonuc["sonuclar"]["AJA-1"]["bitti"], r"^\d{4}-\d{2}-\d{2}T")

    async def test_ardisik_hatada_durur(self):
        hata = {"tur": "hata", "ayrinti": "sonuç satırı yok"}
        plan = {"AJA-%d" % i: [hata] for i in range(1, 4)}
        ajan = SahteAjan(plan=plan)
        worker, veri = await self.calistir(ajan, girdi(6, hesaplar=("02",), sinir=3))
        async with worker:
            h = await self.baslat(veri)
            d = await durum_bekle(h, lambda d: d["duraklatma_nedeni"] == "ardisik_hata")
            self.assertEqual(d["sayilar"]["hata"], 3)
            self.assertEqual(len(ajan.cagrilar), 3)
            await h.signal(akis.KuyrukAkisi.devam)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"]["pr"], 3)
        self.assertEqual(sonuc["sayilar"]["hata"], 3)

    async def test_engel_ve_gereksiz_hata_sayilmaz(self):
        plan = {
            "AJA-1": [{"tur": "engel", "ayrinti": "anahtar yok"}],
            "AJA-2": [{"tur": "gereksiz", "ayrinti": "zaten var"}],
            "AJA-3": [{"tur": "kapsam_disi", "ayrinti": "metaops"}],
        }
        ajan = SahteAjan(plan=plan)
        worker, veri = await self.calistir(ajan, girdi(4, hesaplar=("02",), sinir=1))
        async with worker:
            h = await self.baslat(veri)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"], {"engel": 1, "gereksiz": 1, "kapsam_disi": 1, "pr": 1})

    async def test_duraklat_yeni_is_vermez(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(4, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            await h.signal(akis.KuyrukAkisi.duraklat)
            kapi.set()
            d = await durum_bekle(h, lambda d: d["sayilar"].get("pr") == 1 and not d["calisan"])
            self.assertEqual(d["duraklatma_nedeni"], "elle")
            await asyncio.sleep(0.2)
            self.assertEqual(len(ajan.cagrilar), 1)
            await h.signal(akis.KuyrukAkisi.devam)
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"]["pr"], 4)

    async def test_durdur_calisani_bitirir_ve_kapanir(self):
        kapi = asyncio.Event()
        ajan = SahteAjan(bekle=kapi)
        worker, veri = await self.calistir(ajan, girdi(4, hesaplar=("02",)))
        async with worker:
            h = await self.baslat(veri)
            await durum_bekle(h, lambda d: d["calisan"] == ["AJA-1"])
            await h.signal(akis.KuyrukAkisi.durdur)
            kapi.set()
            sonuc = await h.result()
        self.assertEqual(sonuc["sayilar"], {"pr": 1})
        self.assertEqual(sonuc["bekleyen"], 3)


if __name__ == "__main__":
    unittest.main()
