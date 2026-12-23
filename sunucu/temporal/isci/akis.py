"""Agentix task queue workflow.

One workflow holds the whole list. Each Claude account runs at most one task
at a time. The workflow has no timer and no schedule: it starts when it is
started and ends when the list is done or when it is told to stop.
"""

import asyncio
from collections import Counter, deque
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

# Task results that are not failures.
ISLENEN = ("pr", "gereksiz", "engel", "kapsam_disi", "yerel")
# Account problems: the account is closed and the task goes back to the queue.
HESAP_SORUNU = ("kota", "giris")


@workflow.defn
class KuyrukAkisi:
    def __init__(self):
        self.gorevler = []
        self.hesaplar = []
        self.bekleyen = deque()
        self.calisan = {}  # account -> (task id, asyncio.Task)
        self.basladi = {}  # account -> start time of its running task
        self.sonuclar = {}
        self.dolu = set()
        self.ardisik_hata = 0
        self.sinir = 5
        self.duraklatma_nedeni = None
        self.durdur_istendi = False
        self.cikarilan = set()  # indexes of tasks taken out of the list

    @workflow.run
    async def run(self, girdi):
        self.gorevler = girdi["gorevler"]
        self.hesaplar = list(girdi["hesaplar"])
        self.sinir = int(girdi.get("ardisik_hata_siniri", 5))
        bitmis = girdi.get("sonuclar") or {}
        self.sonuclar = dict(bitmis)
        self.bekleyen = deque(i for i, g in enumerate(self.gorevler) if g["kimlik"] not in bitmis)

        while True:
            self._bitenleri_isle()
            if self.durdur_istendi and not self.calisan:
                break
            if not self.bekleyen and not self.calisan:
                break
            if self.duraklatma_nedeni is None and not self.durdur_istendi:
                self._is_ver()
            await workflow.wait_condition(self._uyanmali)

        return self.durum()

    def _bos_hesaplar(self):
        return [h for h in self.hesaplar if h not in self.calisan and h not in self.dolu]

    def _uyanmali(self):
        if any(t.done() for _, t in self.calisan.values()):
            return True
        if self.durdur_istendi and not self.calisan:
            return True
        return (
            self.duraklatma_nedeni is None
            and not self.durdur_istendi
            and bool(self.bekleyen)
            and bool(self._bos_hesaplar())
        )

    def _is_ver(self):
        for h in self._bos_hesaplar():
            if not self.bekleyen:
                return
            i = self.bekleyen.popleft()
            self.calisan[h] = (i, asyncio.ensure_future(self._calistir(self.gorevler[i], h)))
            self.basladi[h] = workflow.now().isoformat()
        if self.bekleyen and not self.calisan and not self._bos_hesaplar():
            self.duraklatma_nedeni = "kota"

    async def _calistir(self, gorev, hesap):
        try:
            return await workflow.execute_activity(
                "ajan_calistir",
                args=[gorev, hesap],
                start_to_close_timeout=timedelta(hours=4),
                heartbeat_timeout=timedelta(minutes=10),
                retry_policy=RetryPolicy(maximum_attempts=2),
            )
        except ActivityError as e:
            return {"tur": "hata", "ayrinti": "etkinlik hatası: %s" % (e.cause or e)}

    def _bitenleri_isle(self):
        for hesap, (i, t) in list(self.calisan.items()):
            if not t.done():
                continue
            del self.calisan[hesap]
            sonuc = t.result()
            kimlik = self.gorevler[i]["kimlik"]
            if sonuc["tur"] in HESAP_SORUNU:
                self.dolu.add(hesap)
                self.bekleyen.appendleft(i)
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
        if self.bekleyen and not self.calisan and not self._bos_hesaplar() and self.duraklatma_nedeni is None:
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
    def gorev_ekle(self, yeni_gorevler):
        """Add tasks at the front of the queue. A known task id is skipped."""
        bilinen = {g["kimlik"] for g in self.gorevler}
        eklenecek = [g for g in yeni_gorevler if g["kimlik"] not in bilinen]
        for g in reversed(eklenecek):
            self.gorevler.append(g)
            self.bekleyen.appendleft(len(self.gorevler) - 1)

    @workflow.signal
    def yeniden_dene(self, girdiler):
        """Put finished tasks back at the front with extra fields, under the same task id.

        Only a finished task is retried. Its old result is removed, so the total stays the same
        and the new result replaces the old one. Unknown, waiting and running tasks are skipped.
        """
        yer = {g["kimlik"]: i for i, g in enumerate(self.gorevler)}
        for g in reversed(girdiler):
            i = yer.get(g.get("kimlik"))
            if i is None or g["kimlik"] not in self.sonuclar:
                continue
            self.gorevler[i] = dict(self.gorevler[i], **g)
            del self.sonuclar[g["kimlik"]]
            self.bekleyen.appendleft(i)

    @workflow.signal
    def listeyi_guncelle(self, girdi):
        """Take waiting tasks out of the list and append new tasks at the end.

        A running or finished task is not taken out. A known task id is not added again.
        Taken-out tasks do not count in the total.
        """
        cikar = set(girdi.get("cikar") or [])
        if cikar:
            kalan = deque()
            for i in self.bekleyen:
                if self.gorevler[i]["kimlik"] in cikar:
                    self.cikarilan.add(i)
                else:
                    kalan.append(i)
            self.bekleyen = kalan
        bilinen = {g["kimlik"] for g in self.gorevler}
        for g in girdi.get("ekle") or []:
            if g["kimlik"] in bilinen:
                continue
            bilinen.add(g["kimlik"])
            self.gorevler.append(g)
            self.bekleyen.append(len(self.gorevler) - 1)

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
            "toplam": len(self.gorevler) - len(self.cikarilan),
            "cikarilan": len(self.cikarilan),
            "bekleyen_kimlikler": [self.gorevler[i]["kimlik"] for i in self.bekleyen],
            "bilinen": [g["kimlik"] for g in self.gorevler],
            "bekleyen": len(self.bekleyen),
            "calisan": sorted(self.gorevler[i]["kimlik"] for i, _ in self.calisan.values()),
            "calisan_ayrinti": [
                {"kimlik": self.gorevler[i]["kimlik"], "hesap": h, "basladi": self.basladi.get(h)}
                for h, (i, _) in sorted(self.calisan.items())
            ],
            "sayilar": dict(Counter(s["tur"] for s in self.sonuclar.values())),
            "sonuclar": self.sonuclar,
            "hesaplar": list(self.hesaplar),
            "dolu_hesaplar": sorted(self.dolu),
            "ardisik_hata": self.ardisik_hata,
            "duraklatma_nedeni": self.duraklatma_nedeni,
            "durdur_istendi": self.durdur_istendi,
        }
