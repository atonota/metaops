"""Workflow tests for the Plane queue with Temporal's local test server.

Plane and the agent are fakes with the real activity names.
"""

import asyncio
import os
import sys
import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

from temporalio import activity  # noqa: E402
from temporalio.exceptions import ApplicationError  # noqa: E402
from temporalio.testing import WorkflowEnvironment  # noqa: E402
from temporalio.worker import Worker  # noqa: E402

import plane_akis  # noqa: E402

KUYRUK = "test-plane"


def gorev(k):
    return {"kimlik": k, "baslik": k, "aciklama": "", "oncelik": "high", "depo": "atonota/idpass",
            "dal": "task/" + k.lower(), "asama": "poc"}


class SahteDunya:
    """A Plane project in memory and an agent with planned results."""

    def __init__(self, n, plan=None, bekle=None):
        self.todo = ["ID-%02d" % (i + 1) for i in range(n)]
        self.yazilan = []
        self.alanlar = []
        self.plan = {k: list(v) for k, v in (plan or {}).items()}
        self.esanli = 0
        self.en_cok = 0
        self.bekle = bekle
        self.shared_file = True
        self.scan_failures = []
        self.proje = "idpass"

    @activity.defn(name="plane_gorev_al")
    async def gorev_al(self, proje, hesap, yayin=None):
        assert proje == self.proje
        if self.scan_failures:
            raise ApplicationError("scan", type=self.scan_failures.pop())
        if yayin is not None:
            if set(yayin["active"]) & set(yayin["done"]):
                raise ValueError("Görev iki kez sayıldı.")
            if self.shared_file and yayin["active"]:
                return None
        if not self.todo or (yayin and self.todo[0] in yayin["done"]):
            return None
        k = self.todo.pop(0)
        self.alanlar.append((k, hesap))
        return {"plane_id": "p-" + k, "gorev": gorev(k)}

    @activity.defn(name="ajan_calistir")
    async def ajan_calistir(self, g, hesap):
        self.esanli += 1
        self.en_cok = max(self.en_cok, self.esanli)
        try:
            if self.bekle is not None:
                await self.bekle.wait()
            await asyncio.sleep(0.01)
            liste = self.plan.get(g["kimlik"])
            if liste:
                return liste.pop(0)
            return {"tur": "pr", "ayrinti": "https://github.com/atonota/idpass/pull/1"}
        finally:
            self.esanli -= 1

    @activity.defn(name="plane_sonuc_yaz")
    async def sonuc_yaz(self, proje, plane_id, sonuc, hesap):
        self.yazilan.append((plane_id, sonuc["tur"], hesap))
        if sonuc["tur"] in ("kota", "giris"):
            self.todo.insert(0, plane_id[2:])


class BakimTest(unittest.TestCase):
    def test_yeni_hesap_kotayi_ve_hata_sayisini_silmez(self):
        akis = plane_akis.PlaneAkisi()
        akis.hesaplar = ["02"]
        akis.dolu.add("02")
        akis.ardisik_hata = 1
        akis.duraklat()
        akis.hesap_ekle("07")
        akis.bakim_sonrasi_devam()
        self.assertIsNone(akis.duraklatma_nedeni)
        self.assertEqual(akis.dolu, {"02"})
        self.assertEqual(akis.ardisik_hata, 1)
        self.assertEqual(akis._bos_hesaplar(), [("07", 0)])

    def test_bakim_baska_duraklamayi_veya_calisan_isi_gecmez(self):
        for neden in ("kota", "plane", "teslim", "ardisik_hata", "elle"):
            akis = plane_akis.PlaneAkisi()
            akis.duraklatma_nedeni = neden
            if neden == "elle":
                akis.calisan[("02", 0)] = ("CC-1", None)
            akis.bakim_sonrasi_devam()
            self.assertEqual(akis.duraklatma_nedeni, neden)


class BakimSonucTest(unittest.IsolatedAsyncioTestCase):
    async def test_bakim_sirasinda_cikan_ilk_engel_kalir(self):
        for tur, engel in (("yerel", "teslim"), ("hata", "ardisik_hata")):
            akis = plane_akis.PlaneAkisi()
            akis.kalici, akis.yayin, akis.sinir = True, False, 1
            akis.duraklat()
            for hesap, sonuc in (("02", tur), ("03", "pr")):
                done = asyncio.get_running_loop().create_future()
                done.set_result({"tur": sonuc})
                akis.calisan[(hesap, 0)] = (hesap, done)
            with patch.object(plane_akis.workflow, "now", return_value=datetime.now(timezone.utc)):
                akis._bitenleri_isle()
            self.assertEqual(akis.duraklatma_nedeni, "elle")
            akis.bakim_sonrasi_devam()
            self.assertEqual(akis.duraklatma_nedeni, engel)

    async def test_bos_kaynagi_yalniz_sabit_kapasite_yeniler(self):
        for kapasite in (None, 8):
            akis = plane_akis.PlaneAkisi()
            akis.kapasite = kapasite
            akis.kaynak_bos = True
            akis.duraklat()
            akis.bakim_sonrasi_devam()
            self.assertEqual(akis.kaynak_bos, kapasite is None)


class PlaneAkisTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.env = await WorkflowEnvironment.start_time_skipping()

    async def asyncTearDown(self):
        await self.env.shutdown()

    async def test_dokuz_ajan_ve_bes_test_isciyi_asmaz(self):
        gate, release = asyncio.Event(), asyncio.Event()
        d = SahteDunya(18, bekle=gate)
        d.proje = "corecore"
        d.plan = {k: [{"tur": "pr", "surum": "a" * 40}] for k in d.todo}
        active, peak, tested = 0, 0, []

        @activity.defn(name="degisiklik_sina")
        async def test(kimlik: str, sha: str) -> dict:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await release.wait()
            tested.append(kimlik)
            active -= 1
            return {"durum": "pass"}

        async def start(h):
            while d.esanli < 9:
                await asyncio.sleep(.02)
            self.assertEqual((await h.query("durum"))["kapasite"], 9)
            gate.set()
            while len(d.alanlar) < 18 or active != 5:
                await asyncio.sleep(.02)
            self.assertFalse(tested)
            release.set()
            while len(d.yazilan) < 18:
                await asyncio.sleep(.02)
            await h.signal("durdur")

        async with asyncio.timeout(25), Worker(
            self.env.client, task_queue=KUYRUK + "-test", activities=[test], max_concurrent_activities=5
        ):
            son = await self.calistir(d, islem=start, ekip=True)
        self.assertEqual((d.en_cok, peak, len(set(tested))), (9, 5, 18))
        self.assertTrue(all(v["ek_test"]["durum"] == "pass" for v in son["sonuclar"].values()))
        self.assertEqual(son["test_kapasitesi"], 5)

    async def calistir(self, dunya, hesaplar=("02", "03"), sinir=5, islem=None, yayin=False, **options):
        async with Worker(self.env.client, task_queue=KUYRUK, workflows=[plane_akis.PlaneAkisi],
                          activities=[dunya.gorev_al, dunya.ajan_calistir, dunya.sonuc_yaz]):
            h = await self.env.client.start_workflow(
                plane_akis.PlaneAkisi.run, {"proje": dunya.proje, "hesaplar": list(hesaplar), "ardisik_hata_siniri": sinir, "yayin": yayin, **options},
                id="t-" + uuid.uuid4().hex, task_queue=KUYRUK)
            if islem:
                await islem(h)
            return await h.result()

    async def test_butun_isler_plane_den_alinir_ve_sonuc_yazilir(self):
        d = SahteDunya(5)
        son = await self.calistir(d)
        self.assertEqual(son["sayilar"], {"pr": 5})
        self.assertEqual(sorted(p for p, _, _ in d.yazilan), ["p-ID-%02d" % i for i in range(1, 6)])
        self.assertTrue(son["kaynak_bos"])

    async def test_yayin_kilit_acilinca_kalanlari_alir(self):
        d = SahteDunya(4)
        son = await self.calistir(d, yayin=True)
        self.assertEqual(son["sayilar"], {"pr": 4})
        self.assertEqual(d.en_cok, 1)
        self.assertEqual(len({p for p, _, _ in d.yazilan}), 4)

    def test_release_limits(self):
        for value in ["51", "0", "-1", "x"]:
            with self.assertRaises(ValueError):
                plane_akis.release_capacity(value)

    async def test_release_reopens_explicit_todo_after_idle_timeout(self):
        d = SahteDunya(1, plan={"ID-01": [{"tur": "engel"}]})

        async def check(h):
            async with asyncio.timeout(10):
                while (await h.query("durum"))["sayilar"] != {"engel": 1}:
                    await asyncio.sleep(0.02)
                d.todo.append("ID-01")
                await self.env.sleep(181)
                while len(d.yazilan) < 2:
                    await asyncio.sleep(0.02)
                await h.signal("durdur")

        son = await self.calistir(d, yayin=True, kapasite=50, islem=check)
        self.assertEqual(son["sayilar"], {"pr": 1})
        self.assertEqual(d.en_cok, 1)
        self.assertEqual([r[1] for r in d.yazilan], ["engel", "pr"])

    async def test_idpass_capacity_and_idle(self):
        gate = asyncio.Event()
        d = SahteDunya(51, bekle=gate)
        d.shared_file = False

        async def check(h):
            async with asyncio.timeout(20):
                while d.esanli < 50:
                    await asyncio.sleep(0.02)
                self.assertEqual(len(d.todo), 1)
                self.assertEqual({a for _, a in d.alanlar}, {"02", "03"})
                gate.set()
                while len(d.yazilan) < 51 or not (await h.query("durum"))["kaynak_bos"]:
                    await asyncio.sleep(0.02)
                await h.signal("duraklat")
                d.todo.append("ID-52")
                await h.signal("yenile")
                self.assertEqual((await h.query("durum"))["duraklatma_nedeni"], "elle")
                await h.signal("devam")
                while len(d.yazilan) < 52:
                    await asyncio.sleep(0.02)
                await h.signal("durdur")

        son = await self.calistir(d, yayin=True, kapasite=50, islem=check)
        self.assertEqual(d.en_cok, 50)
        self.assertEqual(len(set(p for p, _, _ in d.yazilan)), 52)
        self.assertEqual(son["sayilar"], {"pr": 52})

    async def test_hesap_ayni_anda_tek_is(self):
        d = SahteDunya(6)
        await self.calistir(d, hesaplar=("02", "03"))
        self.assertLessEqual(d.en_cok, 2)

    async def test_kotada_is_plane_e_geri_doner_ve_baska_hesap_alir(self):
        d = SahteDunya(2, plan={"ID-01": [{"tur": "kota", "ayrinti": "limit"}]})
        son = await self.calistir(d, hesaplar=("02", "03"))
        self.assertEqual(son["sayilar"], {"pr": 2})
        self.assertEqual(len(son["dolu_hesaplar"]), 1)
        self.assertIn(("p-ID-01", "kota", son["dolu_hesaplar"][0]), d.yazilan)

    async def test_butun_hesaplar_doluysa_durur_ve_devam_bekler(self):
        d = SahteDunya(1, plan={"ID-01": [{"tur": "kota", "ayrinti": "limit"}]})

        async def islem(h):
            for _ in range(100):
                durum = await h.query("durum")
                if durum["duraklatma_nedeni"] == "kota":
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(durum["duraklatma_nedeni"], "kota")
            await h.signal("devam")

        son = await self.calistir(d, hesaplar=("02",), islem=islem)
        self.assertEqual(son["sayilar"], {"pr": 1})

    async def test_ardisik_hatada_durur(self):
        plan = {"ID-%02d" % i: [{"tur": "hata", "ayrinti": "x"}] for i in range(1, 5)}
        d = SahteDunya(4, plan=plan)

        async def islem(h):
            for _ in range(100):
                durum = await h.query("durum")
                if durum["duraklatma_nedeni"]:
                    break
                await asyncio.sleep(0.05)
            self.assertEqual(durum["duraklatma_nedeni"], "ardisik_hata")
            await h.signal("durdur")

        son = await self.calistir(d, hesaplar=("02",), sinir=2, islem=islem)
        self.assertEqual(son["sayilar"], {"hata": 2})
        self.assertEqual(len(d.todo), 2)

    async def test_durdur_calisani_bitirir_yeni_is_almaz(self):
        bekle = asyncio.Event()
        d = SahteDunya(4, bekle=bekle)

        async def islem(h):
            for _ in range(100):
                if (await h.query("durum"))["calisan"]:
                    break
                await asyncio.sleep(0.05)
            await h.signal("durdur")
            bekle.set()

        son = await self.calistir(d, hesaplar=("02",), islem=islem)
        self.assertEqual(son["sayilar"], {"pr": 1})
        self.assertEqual(len(d.todo), 3)

    async def test_yenile_bos_kaynagi_yeniden_sorar(self):
        bekle = asyncio.Event()
        d = SahteDunya(2, bekle=bekle)

        async def islem(h):
            # Two accounts, two tasks: the third claim finds Plane empty while the agents work.
            for _ in range(100):
                if (await h.query("durum"))["kaynak_bos"]:
                    break
                await asyncio.sleep(0.05)
            d.todo.append("ID-03")
            await h.signal("yenile")
            bekle.set()

        son = await self.calistir(d, hesaplar=("02", "03", "04"), islem=islem)
        self.assertEqual(son["sayilar"], {"pr": 3})


    async def test_tek_seferlik_kuyruk_sinir_sonrasi_tekrar_dener(self):
        d = SahteDunya(1)
        d.proje = "corecore"
        d.scan_failures = ["PlaneScanDeferred"]
        async with asyncio.timeout(12):
            son = await self.calistir(d, kalici=False)
        self.assertEqual(son["sayilar"], {"pr": 1})

    async def test_sinir_sonrasi_yeni_sinyal_olmadan_tek_gorev(self):
        d = SahteDunya(1)
        d.proje = "corecore"
        d.scan_failures = ["PlaneScanDeferred"] * 6

        async def check(h):
            async with asyncio.timeout(10):
                for left in range(5, -1, -1):
                    while len(d.scan_failures) > left:
                        await asyncio.sleep(0.02)
                    await self.env.sleep(68)
                while not d.yazilan:
                    await asyncio.sleep(0.02)
                await h.signal("durdur")

        son = await self.calistir(d, islem=check)
        self.assertEqual(son["sayilar"], {"pr": 1})
        self.assertIsNone(son["duraklatma_nedeni"])
        self.assertEqual(len(d.alanlar), 1)

    async def test_elle_durdurma_sinir_beklemesini_keser(self):
        d = SahteDunya(1)
        d.proje = "corecore-web"
        d.scan_failures = ["PlaneScanDeferred"]

        async def check(h):
            async with asyncio.timeout(10):
                while d.scan_failures:
                    await asyncio.sleep(0.02)
                await h.signal("duraklat")
                await self.env.sleep(70)
                self.assertEqual((await h.query("durum"))["duraklatma_nedeni"], "elle")
                await h.signal("durdur")

        await self.calistir(d, islem=check)
        self.assertEqual(d.alanlar, [])

    async def test_corecore_kuyrugu_bosalinca_kapanmaz(self):
        # The queue must not stop: a task added later is still claimed.
        d = SahteDunya(2)
        d.proje = "corecore"

        async def islem(h):
            for _ in range(100):
                s = await h.query("durum")
                if s["kaynak_bos"] and not s["calisan"] and s["sayilar"].get("pr") == 2:
                    break
                await asyncio.sleep(0.05)
            desc = await h.describe()
            self.assertEqual(desc.status.name, "RUNNING")
            d.todo.append("ID-03")
            await h.signal("yenile")
            for _ in range(100):
                if (await h.query("durum"))["sayilar"].get("pr") == 3:
                    break
                await asyncio.sleep(0.05)
            await h.signal("durdur")

        son = await self.calistir(d, islem=islem)
        self.assertEqual(son["sayilar"], {"pr": 3})

    async def test_corecore_biten_is_plane_i_yeniden_sorar(self):
        # No timer: a finished agent is the event that looks at Plane again.
        bekle = asyncio.Event()
        d = SahteDunya(1, bekle=bekle)
        d.proje = "corecore"

        async def islem(h):
            for _ in range(100):
                if (await h.query("durum"))["kaynak_bos"]:
                    break
                await asyncio.sleep(0.05)
            d.todo.append("ID-02")
            bekle.set()
            for _ in range(100):
                if (await h.query("durum"))["sayilar"].get("pr") == 2:
                    break
                await asyncio.sleep(0.05)
            await h.signal("durdur")

        son = await self.calistir(d, islem=islem)
        self.assertEqual(son["sayilar"], {"pr": 2})


if __name__ == "__main__":
    unittest.main()
