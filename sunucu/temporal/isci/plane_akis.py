# SPDX-License-Identifier: MIT
"""Queue workflow that takes its tasks from one Plane project.

By default the queue closes when empty and runs one job per account.
An explicit idpass release capacity enables shared accounts and idle refresh.
"""

import asyncio
from collections import Counter
from dataclasses import replace
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError

# Task results that are not failures.
ISLENEN = ("bol", "pr", "gereksiz", "engel", "kapsam_disi", "yerel")
# Account problems: the account is closed, the task goes back to "Todo".
HESAP_SORUNU = ("kota", "giris")
PLANE_DENEME = RetryPolicy(maximum_attempts=5, initial_interval=timedelta(seconds=5))
KALICI_TARAMA = replace(PLANE_DENEME, non_retryable_error_types=["PlaneScanDeferred"])


def release_capacity(value):
    capacity = int(value)
    if not 1 <= capacity <= 50:
        raise ValueError("idpass kapasitesi 1 ile 50 arasında olmalı.")
    return capacity


@workflow.defn
class PlaneAkisi:
    def __init__(self):
        self.proje = None
        self.hesaplar = []
        self.kapasite = None
        self.ekip = False
        self.testler = {}
        self.calisan = {}  # (account, slot) -> (task id, asyncio.Task)
        self.basladi = {}
        self.sonuclar = {}
        self.dolu = set()
        self.ardisik_hata = 0
        self.sinir = 5
        self.duraklatma_nedeni = None
        self.bakim_engeli = None
        self.durdur_istendi = False
        self.kaynak_bos = False
        self.alinan = 0

    @workflow.run
    async def run(self, girdi):
        self.proje = girdi["proje"]
        self.yayin = self.proje == "idpass" and girdi.get("yayin", False)
        # A product queue stays open when Plane is empty. It looks at Plane
        # again only on an event: a finished agent or the "yenile" signal.
        # There is no timer, so this is not a polling loop.
        self.kalici = girdi.get("kalici", self.proje != "idpass")
        self.hesaplar = list(girdi["hesaplar"])
        if girdi.get("ekip"):
            self.ekip_kur()
            self.dolu = set(girdi.get("exhausted", []))
            self.ardisik_hata = girdi.get("errors", 0)
        if self.yayin and "kapasite" in girdi:
            self.kapasite = release_capacity(girdi["kapasite"])
            self.sonuclar = girdi.get("previous", {})
            self.alinan = girdi.get("total", 0)
            self.dolu = set(girdi.get("exhausted", []))
            self.ardisik_hata = girdi.get("errors", 0)
        self.sinir = int(girdi.get("ardisik_hata_siniri", 5))
        while True:
            self._bitenleri_isle()
            if self._bitmeli():
                break
            if self.duraklatma_nedeni is None and not self.durdur_istendi:
                await self._is_ver()
            if self.kapasite and self.kaynak_bos and not self.durdur_istendi and not self.duraklatma_nedeni:
                if not self.calisan and workflow.info().is_continue_as_new_suggested():
                    workflow.continue_as_new(dict(girdi, previous=self.sonuclar, total=self.alinan,
                                                  hesaplar=self.hesaplar, exhausted=sorted(self.dolu),
                                                  errors=self.ardisik_hata))
                try:
                    await workflow.wait_condition(
                        lambda: self._uyanmali() or bool(self.duraklatma_nedeni) or self.durdur_istendi,
                        timeout=timedelta(minutes=3))
                except asyncio.TimeoutError:
                    self.kaynak_bos = False
            else:
                if (self.kalici and self.kaynak_bos and not self.calisan and not self.testler
                        and workflow.info().is_continue_as_new_suggested()):
                    yeni = dict(girdi, hesaplar=self.hesaplar)
                    if self.ekip:
                        yeni.update(ekip=True, exhausted=sorted(self.dolu), errors=self.ardisik_hata)
                    workflow.continue_as_new(yeni)
                await workflow.wait_condition(self._uyanmali)
        return self.durum()

    def _bos_hesaplar(self):
        if not self.hesaplar:
            return []
        n = len(self.hesaplar)
        if self.ekip:
            free = [(h, i) for i in range(9) for h in self.hesaplar
                    if h not in self.dolu and (h, i) not in self.calisan]
            return free[:max(0, 9 - len(self.calisan))]
        slots = [(self.hesaplar[i % n], i // n) for i in range(self.kapasite or n)]
        free = [s for s in slots if s not in self.calisan and s[0] not in self.dolu]
        return free[:max(0, self.kapasite - len(self.calisan))] if self.kapasite else free

    def _bitmeli(self):
        return not self.testler and not self.calisan and (self.durdur_istendi
                                     or (self.kaynak_bos and not self.kapasite and not self.kalici))

    def _uyanmali(self):
        if any(t.done() for t in self.testler):
            return True
        if any(t.done() for _, t in self.calisan.values()):
            return True
        if self._bitmeli():
            return True
        return (self.duraklatma_nedeni is None and not self.durdur_istendi and not self.kaynak_bos
                and bool(self._bos_hesaplar()))

    async def _is_ver(self):
        # One claim at a time, so two accounts never get the same Plane item.
        for slot in self._bos_hesaplar():
            h = slot[0]
            if self.kapasite or self.ekip:
                self._bitenleri_isle()
                if slot not in self._bos_hesaplar():
                    continue
            if self.kaynak_bos or self.durdur_istendi or self.duraklatma_nedeni:
                return
            try:
                args = [self.proje, h]
                if self.yayin:
                    # In persistent mode only Plane can reopen a task. Never retry an
                    # unacknowledged write or overwrite work awaiting delivery.
                    done = [key for key, result in self.sonuclar.items()
                            if not self.kapasite or "plane_yazilamadi" in result or result["tur"] == "yerel"]
                    args.append({"active": [key for key, _ in self.calisan.values()], "done": done})
                alinan = await workflow.execute_activity(
                    "plane_gorev_al", args=args,
                    start_to_close_timeout=timedelta(minutes=5),
                    retry_policy=KALICI_TARAMA if self.kalici else PLANE_DENEME)
            except ActivityError as exc:
                if (self.kalici and isinstance(exc.cause, ApplicationError)
                        and exc.cause.type == "PlaneScanDeferred"):
                    # This queue normally wakes only on a Plane event. A
                    # throttled scan must retry even if no other task changes.
                    try:
                        await workflow.wait_condition(
                            lambda: bool(self.duraklatma_nedeni) or self.durdur_istendi,
                            timeout=timedelta(seconds=65))
                    except asyncio.TimeoutError:
                        pass
                    return
                self.duraklatma_nedeni = "plane"
                return
            if alinan is None:
                self.kaynak_bos = True
                return
            self.alinan += 1
            kimlik = alinan["gorev"]["kimlik"]
            if self.kapasite:
                # The previous attempt stays in Temporal history and Plane comments.
                self.sonuclar.pop(kimlik, None)
            self.calisan[slot] = (kimlik, asyncio.ensure_future(self._calistir(alinan, h)))
            self.basladi[slot] = workflow.now().isoformat()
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
        if "plane_rev" in alinan:
            sonuc = dict(sonuc, plane_rev=alinan["plane_rev"])
        try:
            await workflow.execute_activity(
                "plane_sonuc_yaz", args=[self.proje, alinan["plane_id"], sonuc, hesap],
                start_to_close_timeout=timedelta(minutes=5), retry_policy=PLANE_DENEME)
        except ActivityError as e:
            sonuc = dict(sonuc, plane_yazilamadi=str(e.cause or e))
        return dict(sonuc, plane_id=alinan["plane_id"])

    def _bitenleri_isle(self):
        for test, (key, sha) in list(self.testler.items()):
            if test.done():
                del self.testler[test]
                try:
                    checks = test.result()
                except ActivityError:
                    checks = {"durum": "not_run"}
                if self.sonuclar.get(key, {}).get("surum") == sha:
                    self.sonuclar[key]["ek_test"] = checks
        for slot, (kimlik, t) in list(self.calisan.items()):
            if not t.done():
                continue
            hesap = slot[0]
            del self.calisan[slot]
            if self.yayin or self.kalici:
                # A completed job can free a file needed by the remaining jobs.
                # In a persistent queue it is also the event to look at Plane again.
                self.kaynak_bos = False
            sonuc = t.result()
            if sonuc["tur"] in HESAP_SORUNU:
                self.dolu.add(hesap)
                self.kaynak_bos = False  # the task is back in "Todo"
                continue
            self.sonuclar[kimlik] = dict(sonuc, hesap=hesap, bitti=workflow.now().isoformat())
            if self.ekip and sonuc["tur"] == "pr" and sonuc.get("surum"):
                # Advisory only. Release the coding slot before waiting for the checks.
                test = workflow.start_activity(
                    "degisiklik_sina", args=[kimlik, sonuc["surum"]],
                    task_queue=workflow.info().task_queue + "-test",
                    schedule_to_close_timeout=timedelta(seconds=90),
                    retry_policy=RetryPolicy(maximum_attempts=1))
                self.testler[test] = (kimlik, sonuc["surum"])
            if sonuc["tur"] == "yerel":
                self._engeli_koru("teslim")
            if sonuc["tur"] in ISLENEN:
                self.ardisik_hata = 0
            else:
                self.ardisik_hata += 1
                if self.ardisik_hata >= self.sinir:
                    self._engeli_koru("ardisik_hata")
        if (not self.calisan and not self._bos_hesaplar() and not self.kaynak_bos
                and self.duraklatma_nedeni is None and not self.durdur_istendi):
            self.duraklatma_nedeni = "kota"

    def _engeli_koru(self, neden):
        if self.duraklatma_nedeni is None:
            self.duraklatma_nedeni = neden
        elif self.duraklatma_nedeni == "elle" and self.bakim_engeli is None:
            self.bakim_engeli = neden

    @workflow.signal
    def ekip_kur(self):
        # Explicit history event. Never change the scheduling of a previous run on replay.
        if self.proje == "corecore" and not self.yayin:
            self.ekip = True

    @workflow.signal
    def duraklat(self):
        if self.duraklatma_nedeni is None:
            self.bakim_engeli = None
            self.duraklatma_nedeni = "elle"

    @workflow.signal
    def devam(self):
        if self.kapasite:
            self.kaynak_bos = False
        self.duraklatma_nedeni = None
        self.dolu.clear()
        self.ardisik_hata = 0

    @workflow.signal
    def bakim_sonrasi_devam(self):
        """Resume a drained queue without resetting quota or error counters."""
        if self.duraklatma_nedeni != "elle" or self.calisan or self.durdur_istendi:
            return
        if self.bakim_engeli or self.ardisik_hata >= self.sinir:
            self.duraklatma_nedeni = self.bakim_engeli or "ardisik_hata"
            return
        if self.kapasite:
            self.kaynak_bos = False
        self.duraklatma_nedeni = None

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
            "kapasite": 9 if self.ekip else self.kapasite or len(self.hesaplar),
            "test_kapasitesi": 5 if self.ekip else 0,
            "toplam": self.alinan,
            "cikarilan": 0,
            "bekleyen": 0,
            "bekleyen_kimlikler": [],
            "bilinen": sorted(set(self.sonuclar) | {k for k, _ in self.calisan.values()}),
            "calisan": sorted(k for k, _ in self.calisan.values()),
            "calisan_ayrinti": [
                {"kimlik": k, "hesap": h[0], "basladi": self.basladi.get(h)}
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
