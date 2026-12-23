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
from temporalio.exceptions import ActivityError, ApplicationError
import onayli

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

    @workflow.run
    async def run(self, girdi):
        try:
            onayli.liste_dogrula(girdi["gorevler"])
            if girdi.get("sonuclar"):
                raise ValueError("Dışarıdan sonuç eklenemez")
        except (ValueError, KeyError, TypeError) as exc:
            raise ApplicationError("Onaylı görev listesi gerekli", non_retryable=True) from exc
        self.gorevler = [dict(g) for g in girdi["gorevler"]]
        self.hesaplar = list(girdi["hesaplar"])
        self.sinir = int(girdi.get("ardisik_hata_siniri", 5))
        self.bekleyen = deque(range(len(self.gorevler)))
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

    def _tekrar(self, kimlikler, turler):
        if not isinstance(kimlikler, list):
            return
        yer = {g["kimlik"]: i for i, g in enumerate(self.gorevler)}
        for k in reversed(kimlikler):
            if not isinstance(k, str) or k not in yer or self.sonuclar.get(k, {}).get("tur") not in turler:
                continue
            del self.sonuclar[k]
            self.bekleyen.appendleft(yer[k])

    @workflow.signal
    def yeniden_dene(self, kimlikler):
        self._tekrar(kimlikler, ("engel", "hata"))

    @workflow.signal
    def ci_duzelt(self, kimlikler):
        self._tekrar(kimlikler, ("pr",))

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
            "toplam": len(self.gorevler),
            "cikarilan": 0,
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
