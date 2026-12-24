# SPDX-License-Identifier: MIT
"""Queue workflow that takes its tasks from one Plane project.

Each account runs at most one task. When an account finishes, the workflow asks
Plane for the next "Todo" item and gives it to that account. The workflow has
no timer and does not poll: when Plane has no task left, it ends after the
running tasks finish. The "yenile" signal asks Plane once more.
"""

import asyncio
from collections import Counter
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

# Task results that are not failures.
ISLENEN = ("pr", "gereksiz", "engel", "kapsam_disi", "yerel")
# Account problems: the account is closed, the task goes back to "Todo".
HESAP_SORUNU = ("kota", "giris")
PLANE_DENEME = RetryPolicy(maximum_attempts=5, initial_interval=timedelta(seconds=5))


@workflow.defn
class PlaneAkisi:
    def __init__(self):
        self.proje = None
        self.hesaplar = []
        self.calisan = {}  # account -> (task id, asyncio.Task)
        self.basladi = {}
        self.sonuclar = {}
        self.dolu = set()
        self.ardisik_hata = 0
        self.sinir = 5
        self.duraklatma_nedeni = None
        self.durdur_istendi = False
        self.kaynak_bos = False
        self.alinan = 0

    @workflow.run
    async def run(self, girdi):
        self.proje = girdi["proje"]
        self.yayin = self.proje == "idpass" and girdi.get("yayin", False)
        self.hesaplar = list(girdi["hesaplar"])
        self.sinir = int(girdi.get("ardisik_hata_siniri", 5))
        while True:
            self._bitenleri_isle()
            if not self.calisan and (self.durdur_istendi or self.kaynak_bos):
                break
            if self.duraklatma_nedeni is None and not self.durdur_istendi:
                await self._is_ver()
            await workflow.wait_condition(self._uyanmali)
        return self.durum()

    def _bos_hesaplar(self):
        return [h for h in self.hesaplar if h not in self.calisan and h not in self.dolu]

    def _uyanmali(self):
        if any(t.done() for _, t in self.calisan.values()):
            return True
        if not self.calisan and (self.durdur_istendi or self.kaynak_bos):
            return True
        return (self.duraklatma_nedeni is None and not self.durdur_istendi and not self.kaynak_bos
                and bool(self._bos_hesaplar()))

    async def _is_ver(self):
        # One claim at a time, so two accounts never get the same Plane item.
        for h in self._bos_hesaplar():
            if self.kaynak_bos or self.durdur_istendi or self.duraklatma_nedeni:
                return
            try:
                args = [self.proje, h]
                if self.yayin:
                    args.append({"active": [key for key, _ in self.calisan.values()],
                                 "done": list(self.sonuclar)})
                alinan = await workflow.execute_activity(
                    "plane_gorev_al", args=args,
                    start_to_close_timeout=timedelta(minutes=5), retry_policy=PLANE_DENEME)
            except ActivityError:
                self.duraklatma_nedeni = "plane"
                return
            if alinan is None:
                self.kaynak_bos = True
                return
            self.alinan += 1
            kimlik = alinan["gorev"]["kimlik"]
            self.calisan[h] = (kimlik, asyncio.ensure_future(self._calistir(alinan, h)))
            self.basladi[h] = workflow.now().isoformat()
        if not self.calisan and not self._bos_hesaplar():
            self.duraklatma_nedeni = "kota"

    async def _calistir(self, alinan, hesap):
        try:
            sonuc = await workflow.execute_activity(
                "ajan_calistir", args=[alinan["gorev"], hesap],
                start_to_close_timeout=timedelta(hours=4), heartbeat_timeout=timedelta(minutes=10),
                retry_policy=RetryPolicy(maximum_attempts=2))
        except ActivityError as e:
            sonuc = {"tur": "hata", "ayrinti": "etkinlik hatası: %s" % (e.cause or e)}
        try:
            await workflow.execute_activity(
                "plane_sonuc_yaz", args=[self.proje, alinan["plane_id"], sonuc, hesap],
                start_to_close_timeout=timedelta(minutes=5), retry_policy=PLANE_DENEME)
        except ActivityError as e:
            sonuc = dict(sonuc, plane_yazilamadi=str(e.cause or e))
        return dict(sonuc, plane_id=alinan["plane_id"])

    def _bitenleri_isle(self):
        for hesap, (kimlik, t) in list(self.calisan.items()):
            if not t.done():
                continue
            del self.calisan[hesap]
            if self.yayin:
                # A completed job can free a file needed by the remaining jobs.
                self.kaynak_bos = False
            sonuc = t.result()
            if sonuc["tur"] in HESAP_SORUNU:
                self.dolu.add(hesap)
                self.kaynak_bos = False  # the task is back in "Todo"
                continue
            self.sonuclar[kimlik] = dict(sonuc, hesap=hesap, bitti=workflow.now().isoformat())
            if sonuc["tur"] == "yerel" and self.duraklatma_nedeni is None:
                self.duraklatma_nedeni = "teslim"
            if sonuc["tur"] in ISLENEN:
                self.ardisik_hata = 0
            else:
                self.ardisik_hata += 1
                if self.ardisik_hata >= self.sinir and self.duraklatma_nedeni is None:
                    self.duraklatma_nedeni = "ardisik_hata"
        if (not self.calisan and not self._bos_hesaplar() and not self.kaynak_bos
                and self.duraklatma_nedeni is None and not self.durdur_istendi):
            self.duraklatma_nedeni = "kota"

    @workflow.signal
    def duraklat(self):
        if self.duraklatma_nedeni is None:
            self.duraklatma_nedeni = "elle"

    @workflow.signal
    def devam(self):
        self.duraklatma_nedeni = None
        self.dolu.clear()
        self.ardisik_hata = 0

    @workflow.signal
    def yenile(self):
        self.kaynak_bos = False

    @workflow.signal
    def hesap_ekle(self, hesap):
        if hesap not in self.hesaplar:
            self.hesaplar.append(hesap)
        self.dolu.discard(hesap)

    @workflow.signal
    def hesap_cikar(self, hesap):
        if hesap in self.hesaplar:
            self.hesaplar.remove(hesap)
        self.dolu.discard(hesap)

    @workflow.signal
    def durdur(self):
        self.durdur_istendi = True

    @workflow.query
    def durum(self):
        return {
            "proje": self.proje,
            "kaynak": "plane",
            "toplam": self.alinan,
            "cikarilan": 0,
            "bekleyen": 0,
            "bekleyen_kimlikler": [],
            "bilinen": sorted(set(self.sonuclar) | {k for k, _ in self.calisan.values()}),
            "calisan": sorted(k for k, _ in self.calisan.values()),
            "calisan_ayrinti": [
                {"kimlik": k, "hesap": h, "basladi": self.basladi.get(h)}
                for h, (k, _) in sorted(self.calisan.items())
            ],
            "sayilar": dict(Counter(s["tur"] for s in self.sonuclar.values())),
            "sonuclar": self.sonuclar,
            "hesaplar": list(self.hesaplar),
            "dolu_hesaplar": sorted(self.dolu),
            "ardisik_hata": self.ardisik_hata,
            "duraklatma_nedeni": self.duraklatma_nedeni,
            "durdur_istendi": self.durdur_istendi,
            "kaynak_bos": self.kaynak_bos,
        }
