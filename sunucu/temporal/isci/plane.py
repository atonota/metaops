# SPDX-License-Identifier: MIT
"""Plane as the task source of the Agentix queue.

Plane holds one project per product. The worker takes the next "Todo" item,
moves it to "In Progress", runs the agent and writes the result back.

Only the standard library is used. The HTTP call is injected, so tests need
no network. No Temporal import here.
"""

import html
import json
import logging
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request

import onayli
from kilit import ayir, kilit, okuma_sirasi, paylar, ortak_oku
import urun

KAYNAK = "agentix-urun"  # external_source of the imported approved tasks
# Plane project name -> (task id prefix, repository)
URUNLER = {"idpass": ("ID", "atonota/idpass"), "corecore": ("CC", "atonota/corecore"),
           "corecore-web": ("CW", "atonota/corecore-web")}
ONCELIK_SIRASI = ("urgent", "high", "medium", "low", "none")
ALINACAK = "Todo"
CALISIYOR = "In Progress"
ENGELLI = "Engelli"
BITTI = "Done"
BIRLESECEK = "Birleşme bekliyor"  # the PR is open; "Done" is written only after the merge
P_RE = re.compile(r"<p>(.*?)</p>", re.S)


def aciklama_html(metin):
    """One paragraph per line, every character escaped."""
    return "".join("<p>%s</p>" % html.escape(satir, quote=False) for satir in metin.split("\n"))


def html_metin(icerik):
    """Inverse of aciklama_html. Other markup is dropped."""
    icerik = icerik or ""
    satirlar = P_RE.findall(icerik)
    if not satirlar:
        satirlar = [icerik]
    return "\n".join(html.unescape(re.sub(r"<br\s*/?>", "\n", re.sub(r"<(?!br)[^>]+>", "", s))) for s in satirlar)


def sonuc_durumu(tur):
    if tur == "pr":
        return BIRLESECEK
    if tur == "gereksiz":
        return BITTI
    if tur in ("kota", "giris"):
        return ALINACAK
    return ENGELLI


def gorev_yap(is_, proje_adi, etiketler, bot):
    """Worker task from a Plane item, or None when the item is not a task of this product.

    An imported item keeps its approved id. A new item gets "<prefix>-P<number>".
    Owner decision, 26 December 2026: a new item counts whether a person or an
    agent with the bot key wrote it. The bot argument stays for callers.
    """
    onek, depo = URUNLER[proje_adi]
    if is_.get("external_source") == KAYNAK and is_.get("external_id"):
        kimlik = is_["external_id"]
    elif not is_.get("external_source") and not is_.get("external_id"):
        kimlik = "%s-P%d" % (onek, int(is_["sequence_id"]))
    else:
        return None
    if not kimlik.startswith(onek + "-"):
        return None
    asama = ""
    for e in is_.get("labels") or []:
        ad = etiketler.get(e if isinstance(e, str) else e.get("id"))
        if ad in urun.ASAMALAR:
            asama = ad
    gorev = {"kimlik": kimlik, "baslik": is_["name"], "aciklama": html_metin(is_.get("description_html")),
             "oncelik": is_.get("priority") or "none", "depo": depo, "dal": "task/" + kimlik.lower(), "asama": asama}
    try:
        urun.gorev_dogrula(gorev)
    except ValueError:
        return None
    return gorev


def onayli_mi(gorev):
    try:
        onayli.is_dogrula(gorev)
        return True
    except ValueError:
        return False


def sonuc_html(sonuc, hesap):
    tur = sonuc.get("tur", "hata")
    satirlar = ["Ajan sonucu: %s" % tur, "Hesap: %s" % hesap]
    if sonuc.get("sure_dk") is not None:
        satirlar.append("Süre: %s dakika" % sonuc["sure_dk"])
    if sonuc.get("ayrinti"):
        satirlar.append("Ayrıntı: %s" % sonuc["ayrinti"])
    if sonuc.get("not"):
        satirlar.append("Not: %s" % sonuc["not"])
    return aciklama_html("\n".join(satirlar))


class TaramaBekliyor(Exception):
    """A scan request was throttled or could not start before the deadline."""


def http_istek(taban, anahtar, zaman_asimi=60, deneme=5, *, tarama=False):
    """Returns call(method, path, body) for the Plane API with the given key."""

    deadline = time.monotonic() + 180 if tarama else None

    def cagir(yontem, yol, govde=None):
        if tarama and yontem == "GET":
            # Budget paginated lists. Never sleep inside the claim lock
            # for the final issue check.
            bekle = okuma_sirasi() if "?" in yol else 0
            if time.monotonic() + bekle >= deadline:
                raise TaramaBekliyor
            if bekle:
                time.sleep(bekle)
        veri = None if govde is None else json.dumps(govde).encode()
        for i in range(deneme):
            istek = urllib.request.Request(taban.rstrip("/") + yol, data=veri, method=yontem,
                                           headers={"X-Api-Key": anahtar, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(istek, timeout=zaman_asimi) as cevap:
                    govde_metin = cevap.read()
                    return json.loads(govde_metin) if govde_metin else {}
            except urllib.error.HTTPError as hata:
                if hata.code == 429 and tarama:
                    raise TaramaBekliyor from hata
                # Plane limits each key per minute. Wait as long as Plane asks, then try again.
                if hata.code == 429 and i < deneme - 1:
                    time.sleep(min(int(hata.headers.get("Retry-After") or 10), 60))
                    continue
                raise
        raise RuntimeError("Plane yanıt vermedi")

    if tarama and os.environ.get("TQ_KILIT") and os.environ.get("TQ_PLANE_PAY", "").endswith("/9"):
        import hashlib
        cagir.scope = hashlib.sha256((taban + "\0" + anahtar).encode()).hexdigest()
        cagir.since = time.time_ns()
    return cagir


def anahtar_oku(yol):
    with open(yol, encoding="utf-8") as f:
        return f.read().strip()


def ortamdan(proje_adi, istek=None):
    """Project from the worker's environment. The key is read from a file, never from argv."""
    alan = os.environ.get("TQ_PLANE_ALAN", "agentix")
    if istek is None:
        istek = http_istek(os.environ["TQ_PLANE_URL"], anahtar_oku(os.environ["TQ_PLANE_ANAHTAR"]))
    projeler = _liste(istek, "/api/v1/workspaces/%s/projects/" % alan)
    # Plane allows no "-" in a project name, so a project is also found by its identifier (CW).
    onek = URUNLER.get(proje_adi, ("",))[0]
    for p in projeler:
        if p["name"] == proje_adi or (onek and p.get("identifier") == onek):
            return Proje(istek, alan, p["id"], proje_adi)
    raise ValueError("Plane'de proje yok: " + proje_adi)


def _gh_json(*args):
    try:
        cikti = subprocess.run(["gh", *args], capture_output=True, text=True, check=True, timeout=30).stdout
        return json.loads(cikti)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


class PrDurumlari:
    """States of all PRs of one branch, or None when GitHub gives no answer.

    One list of open PRs answers most questions. A merged branch stays merged, so
    that answer is kept. This saves the hourly GitHub limit of the account.
    """

    def __init__(self, oku=_gh_json, saat=time.monotonic):
        self.oku, self.saat, self.acik, self.biten = oku, saat, {}, {}

    def __call__(self, depo_dal):
        depo, dal = depo_dal
        durumlar, son = self.biten.get(depo_dal, (None, 0))
        if durumlar is not None and self.saat() < son:
            return durumlar
        an, acik = self.acik.get(depo, (None, None))
        if an is None or self.saat() - an > 60:
            liste = self.oku("pr", "list", "-R", depo, "--state", "open", "--limit", "500", "--json", "headRefName")
            if liste is None:
                return None
            acik = {p["headRefName"] for p in liste}
            self.acik[depo] = (self.saat(), acik)
        if dal in acik:
            return ["OPEN"]
        liste = self.oku("pr", "list", "-R", depo, "--head", dal, "--state", "all", "--json", "state")
        if liste is None:
            return None
        durumlar = [p["state"] for p in liste]
        # "No PR" can change when the task starts, so it is kept only for ten minutes.
        if durumlar != ["CLOSED"]:
            self.biten[depo_dal] = durumlar, float("inf") if "MERGED" in durumlar else self.saat() + 600
        return durumlar


pr_durumlari = PrDurumlari()


def ortak_pr(depo_dal):
    """Use the repository's own task branch. Never interpret an error as an empty list."""
    repo, branch = depo_dal
    if repo not in {r for _, r in URUNLER.values()} or not re.fullmatch(r"task/[a-z]+-p[0-9]+", branch):
        raise ValueError("Geçersiz görev dalı.")

    def read():
        rows = _gh_json("api", f"repos/{repo}/pulls?state=all&head=atonota:{branch}&per_page=100",
                        "--jq", "map({state,merged_at})")
        if not isinstance(rows, list) or len(rows) >= 100:
            raise TaramaBekliyor
        states = []
        for row in rows:
            if row.get("state") not in ("open", "closed") or "merged_at" not in row:
                raise TaramaBekliyor
            states.append("MERGED" if row["merged_at"] else row["state"].upper())
        return ["OPEN"] if "OPEN" in states else states

    # A cached blocker can postpone a claim. Never reuse absence to release one.
    return ortak_oku("pr:" + repo + ":" + branch, read, 60, cacheable=lambda rows: rows == ["OPEN"])[1]


def on_sartlar(metin):
    """Task ids that must be merged before this task starts."""
    satir = re.search(r"^BAŞLAMA ŞARTI:.*$", metin, re.M)
    return re.findall(r"\b(?:ID|CC|CW)-P\d+\b", satir[0]) if satir else []


def dosyalar(metin):
    satir = re.search(r"^Referans:(.*)$", metin, re.M)
    return {d.strip().rstrip(".") for d in satir[1].split(",") if "/" in d} if satir else set()


def yazilacak(baslik, metin):
    yollar = dosyalar(metin)
    if urun.ortak_okuma(baslik, metin):
        yollar.discard(urun.SDK_KILAVUZ)
    return yollar


def kaynak_var():
    """Keep capacity for Plane, Temporal and CI. Only defer unclaimed work."""
    if os.environ.get("TQ_TEST_HAVUZU") != "1":
        return True
    with open("/proc/meminfo", encoding="ascii") as f:
        free_kib = next(int(s.split()[1]) for s in f if s.startswith("MemAvailable:"))
    disk = shutil.disk_usage(os.environ["TQ_CALISMA_KOK"])
    return free_kib >= 16 * 1024**2 and disk.free >= 40 * 1024**3


def _liste(istek, yol):
    scope = getattr(istek, "scope", None)
    if isinstance(scope, str):
        return ortak_oku(scope + yol, lambda: _hepsi(istek, yol), 120)[1]
    return _hepsi(istek, yol)


def _hepsi(istek, yol):
    sonuc, imlec = [], None
    while True:
        ayrac = "&" if "?" in yol else "?"
        cevap = istek("GET", yol + ayrac + "per_page=100" + ("&cursor=" + imlec if imlec else ""))
        if isinstance(cevap, list):
            return cevap
        sonuc.extend(cevap.get("results") or [])
        if not cevap.get("next_page_results") or not cevap.get("next_cursor"):
            return sonuc
        imlec = cevap["next_cursor"]



def plane_payi():
    """This worker's share of one project, from TQ_PLANE_PAY such as "1/2".

    Two Temporal servers can serve the same project. Each server takes only the
    items whose number leaves its remainder, so no item is claimed twice.
    Without the setting the worker takes every item.
    """
    deger = os.environ.get("TQ_PLANE_PAY", "0/1")
    eslesme = re.fullmatch(r"(\d+)/(\d+)", deger)
    if not eslesme or int(eslesme[2]) < 1 or int(eslesme[1]) >= int(eslesme[2]):
        raise ValueError("TQ_PLANE_PAY geçersiz: %s. Örnek: 0/2" % deger)
    return int(eslesme[1]), int(eslesme[2])

class Proje:
    def __init__(self, istek, alan, proje_id, proje_adi, prlar=pr_durumlari):
        self.istek = istek
        self._prlar = prlar
        self._pr_bellek = {}
        self.ad = proje_adi
        self.pay_acik = lambda pay: False
        self.yol = "/api/v1/workspaces/%s/projects/%s" % (alan, proje_id)
        self._durumlar = None
        self._bot = None

    def durumlar(self):
        if self._durumlar is None:
            self._durumlar = {d["name"]: d["id"] for d in _liste(self.istek, self.yol + "/states/")}
        return self._durumlar

    def bot(self):
        if self._bot is None:
            self._bot = self.istek("GET", "/api/v1/users/me/")["id"]
        return self._bot

    def isler(self):
        return _hepsi(self.istek, self.yol + "/issues/")

    def etiketler(self):
        return {e["id"]: e["name"] for e in _liste(self.istek, self.yol + "/labels/")}

    def durum_yap(self, plane_id, durum_adi):
        self.istek("PATCH", "%s/issues/%s/" % (self.yol, plane_id), {"state": self.durumlar()[durum_adi]})

    def yorum(self, plane_id, icerik_html):
        self.istek("POST", "%s/issues/%s/comments/" % (self.yol, plane_id), {"comment_html": icerik_html})

    def _kapanis_yorumu(self, plane_id, metin):
        # A second scan may follow a successful comment and a rejected PATCH.
        if os.environ.get("TQ_KILIT"):
            notes = _hepsi(self.istek, f"{self.yol}/issues/{plane_id}/comments/")
            if any(not row.get("deleted_at") and row.get("created_by") == self.bot()
                   and html_metin(row.get("comment_html")) == metin for row in notes):
                return
        self.yorum(plane_id, aciklama_html(metin))

    def baglanti(self, plane_id, url, baslik):
        # Plane rejects a repeated address, and a task that ran again keeps its PR link.
        yol = "%s/issues/%s/links/" % (self.yol, plane_id)
        if url not in [b.get("url") for b in _hepsi(self.istek, yol)]:
            self.istek("POST", yol, {"url": url, "title": baslik})

    def _pr(self, kimlik):
        depo = {onek: d for onek, d in URUNLER.values()}[kimlik.split("-")[0]]
        if kimlik not in self._pr_bellek:
            self._pr_bellek[kimlik] = self._prlar((depo, "task/" + kimlik.lower()))
        return self._pr_bellek[kimlik]

    def _birlesti(self, kimlik, isler):
        """True when the task's PR is merged.

        GitHub is asked for "Done" items too: before 29 December 2026 the worker
        wrote "Done" as soon as the PR was open.
        """
        onek, no = kimlik.split("-P")
        bu_proje = onek == URUNLER[self.ad][0]
        if bu_proje:
            is_ = isler.get(int(no))
            d = self.durumlar()
            if is_ is None or is_.get("state") not in (d[BITTI], d[BIRLESECEK]):
                return False
            pr_gerekmedi = is_["state"] == d[BITTI]
        prlar = self._pr(kimlik)
        # A task that needed no PR ends as "Done" without one.
        return prlar is not None and ("MERGED" in prlar or (bu_proje and pr_gerekmedi and not prlar))

    def _dosya_tutan(self, isler, bakilan):
        """True when a running task or an open PR of another task names one of these files."""
        d = self.durumlar()
        for no, is_ in isler.items():
            if is_.get("state") not in (d[CALISIYOR], d[BIRLESECEK], d[BITTI]):
                continue
            if not bakilan & dosyalar(html_metin(is_.get("description_html"))):
                continue
            if is_["state"] == d[CALISIYOR] or "OPEN" in (self._pr("%s-P%d" % (URUNLER[self.ad][0], no)) or []):
                return True
        return False

    def _bekler(self, is_, isler):
        metin = html_metin(is_.get("description_html"))
        if not all(self._birlesti(k, isler) for k in on_sartlar(metin)):
            return True
        bakilan = dosyalar(metin) if os.environ.get("TQ_PLANE_DOSYA") == "1" else set()
        if bakilan and os.environ.get("TQ_TEK_GOREV") == "1":
            bakilan = yazilacak(is_["name"], metin)
        return bool(bakilan) and self._dosya_tutan(isler, bakilan)

    def birlesenleri_bitir(self, isler):
        """Moves items that wait for a merge: merged to "Done", closed unmerged to "Engelli"."""
        d, (pay, bolen) = self.durumlar(), plane_payi()
        for no, is_ in isler.items():
            if is_.get("state") != d[BIRLESECEK] or no % bolen != pay:
                continue
            kimlik = is_.get("external_id") or "%s-P%d" % (URUNLER[self.ad][0], no)
            prlar = self._pr(kimlik)
            if not prlar or "OPEN" in prlar:
                continue
            yeni = BITTI if "MERGED" in prlar else ENGELLI
            if yeni == ENGELLI:
                self._kapanis_yorumu(is_["id"],
                    "PR birleşmeden kapandı. İşin kodu ana dalda olmayabilir.\n"
                    "Kodu ana dalda arayın. Kod varsa işi “Done” yapın. Kod yoksa işi “Todo” yapın.")
            self.durum_yap(is_["id"], yeni)
            is_["state"] = d[yeni]

    def gorev_al(self, hesap):
        """Claims the next Todo item: urgent first, then the oldest number.

        An item that is not a valid task goes to "Engelli" with a comment, so a
        person sees why it was skipped. An item whose start condition is not met
        stays in "Todo" and the next item is tried.
        """
        pay, bolen = plane_payi()
        todo = self.durumlar()[ALINACAK]
        basla = time.time_ns()
        yardim = paylar() if self.ad == "corecore" and bolen in (6, 9) else set()
        scope = getattr(self.istek, "scope", None)
        if isinstance(scope, str) and self.ad == "corecore":
            # Only join a read that overlapped this scan. Keep its original timestamp
            # for file locks. A fresh GET inside the issue lock still guards every claim.
            basla, hepsi = ortak_oku(scope + self.yol + "/issues/", self.isler, 45, self.istek.since)
            self._prlar = ortak_pr
        else:
            hepsi = self.isler()
        numarali = {int(i["sequence_id"]): i for i in hepsi}
        self._pr_bellek = {}
        self.birlesenleri_bitir(numarali)
        adaylar = [i for i in hepsi if i.get("state") == todo
                   and int(i["sequence_id"]) % bolen in yardim | {pay}
                   and not (self.ad == "idpass" and i.get("external_source") == "idpass-release")]
        adaylar.sort(key=lambda i: (int(i["sequence_id"]) % bolen != pay, ONCELIK_SIRASI.index(i.get("priority") or "none"), int(i["sequence_id"])))
        etiketler = self.etiketler() if adaylar else {}
        for is_ in adaylar:
            alt = [i for i in hepsi if i.get("parent") == is_["id"]]
            if any(i["state"] != self.durumlar()[BITTI] for i in alt):
                continue
            gorev = gorev_yap(is_, self.ad, etiketler, self.bot())
            if gorev is None:
                self.durum_yap(is_["id"], ENGELLI)
                self.yorum(is_["id"], aciklama_html(
                    "Ajan bu işi almadı. İş bu ürünün görevi değil.\n"
                    "Görevi doğru Plane projesinde açın."))
                continue
            if self._bekler(is_, numarali):
                continue
            if alt:
                gorev["baslik"] = ("Alt işler tamamlandı. Bütünlüğü doğrula. " + gorev["baslik"])[:255]
            if os.environ.get("TQ_KILIT"):
                yollar = dosyalar(gorev["aciklama"]) if os.environ.get("TQ_PLANE_DOSYA") == "1" else set()
                if yollar and os.environ.get("TQ_TEK_GOREV") == "1":
                    yollar = yazilacak(gorev["baslik"], gorev["aciklama"])
                with ayir(gorev["kimlik"], yollar, basla) as uygun:
                    kaynak = int(is_["sequence_id"]) % bolen
                    if not uygun or (kaynak != pay and (kaynak not in paylar() or not self.pay_acik(kaynak))):
                        continue
                    if not kaynak_var():
                        raise TaramaBekliyor("Sunucunun boş belleği veya disk alanı azaldı.")
                    simdi = self.istek("GET", f"{self.yol}/issues/{is_['id']}/")
                    if (simdi["id"] != is_["id"] or simdi["state"] != todo
                            or simdi["updated_at"] != is_["updated_at"] or simdi.get("archived_at")
                            or simdi.get("deleted_at") or simdi.get("is_draft")):
                        continue
                    self.durum_yap(is_["id"], CALISIYOR)
            else:
                self.durum_yap(is_["id"], CALISIYOR)
            not_ = "Ajan işe başladı. Hesap: %s" % hesap
            if not onayli_mi(gorev):
                not_ += "\nBu görev onaylı ilk listede yok ya da Plane'de değiştirilmiş."
            try:
                self.yorum(is_["id"], aciklama_html(not_))
            except TaramaBekliyor:
                # The confirmed state change owns the task. Do not orphan it
                # or claim another one because of a rate-limited audit note.
                logging.getLogger(__name__).warning(
                    "Plane 429: %s için başlangıç yorumu yazılamadı.", gorev["kimlik"])
            return {"plane_id": is_["id"], "gorev": gorev}
        return None

    def alt_isler(self, plane_id, veri):
        """Stage a bounded plan in Backlog before releasing it. Retries reuse existing children."""
        ana = self.istek("GET", f"{self.yol}/issues/{plane_id}/")
        d = self.durumlar()
        if ana["state"] != d[CALISIYOR]:
            return
        kimlik = ana.get("external_id") or "%s-P%d" % (URUNLER[self.ad][0], ana["sequence_id"])
        kaynak = PrDurumlari() if self._prlar is pr_durumlari else self._prlar
        prlar = kaynak((URUNLER[self.ad][1], "task/" + kimlik.lower()))
        if prlar is None:
            raise ConnectionError("PR bilgisi alınamadı.")
        try:
            plan = json.loads(veri)
        except (TypeError, ValueError):
            plan = None
        if (not isinstance(veri, str) or len(veri) > 6000 or ana.get("parent") or not isinstance(plan, list) or not 2 <= len(plan) <= 6
                or any(not isinstance(v, str) or not 10 <= len(v.strip()) <= 800
                       or len(v.splitlines()) != 1 for v in plan)
                or len(set(v.strip().casefold() for v in plan)) != len(plan)
                or prlar):
            self.yorum(plane_id, aciklama_html("Alt işler doğrulanamadı. Planı ve mevcut PR kaydını kontrol edin."))
            self.durum_yap(plane_id, ENGELLI)
            return
        var = [i for i in self.isler() if i.get("parent") == plane_id]
        onceki = None
        sira = []
        if var and (len(var) > len(plan) or any(not i["name"].startswith(f"{kimlik} (") for i in var)):
            self.durum_yap(plane_id, ENGELLI)
            return
        for n, parca in enumerate(plan, 1):
            ad = f"{kimlik} ({n}/{len(plan)}) {parca}"[:240]
            metin = ("BAŞLAMA ŞARTI: " + onceki + "\n" if onceki else "")
            metin += f"Alt iş {n}. Yalnız şu parçayı tamamla. {parca}\n"
            metin += "Ana işin kapsamı ve kuralları aşağıdadır.\n" + html_metin(ana.get("description_html"))
            es = next((i for i in var if i["name"] == ad and html_metin(i.get("description_html")) == metin), None)
            if es:
                var.remove(es)
            elif var or len(metin) > 30000:
                self.yorum(plane_id, aciklama_html("Mevcut alt işler veya metin uzunluğu planla uyuşmuyor."))
                self.durum_yap(plane_id, ENGELLI)
                return
            else:
                es = self.istek("POST", self.yol + "/issues/", dict(name=ad, parent=plane_id,
                    priority=ana["priority"], state=d["Backlog"], description_html=aciklama_html(metin)))
            if es.get("parent") != plane_id:
                raise ValueError("Alt işin üst görevi doğrulanamadı.")
            onceki = "%s-P%d" % (URUNLER[self.ad][0], es["sequence_id"])
            sira.append(es)
        if var:
            self.durum_yap(plane_id, ENGELLI)
            return
        for i in sira:
            if i["state"] == d["Backlog"]:
                self.durum_yap(i["id"], ALINACAK)
        self.yorum(plane_id, aciklama_html(f"İş {len(plan)} parçaya ayrıldı. Son kontrolde tüm parçalar birlikte sınanacak."))
        self.durum_yap(plane_id, ALINACAK)

    def sonuc_yaz(self, plane_id, sonuc, hesap):
        tur = sonuc.get("tur", "hata")
        if tur == "bol":
            with kilit("plan-" + plane_id):
                if os.environ.get("TQ_TEK_GOREV") == "1":
                    current = self.istek("GET", f"{self.yol}/issues/{plane_id}/")
                    if current["state"] == self.durumlar()[CALISIYOR]:
                        self._kapanis_yorumu(plane_id, "Ajan bölme istedi. Yeni görev açılmadı.")
                        self.durum_yap(plane_id, ENGELLI)
                    return
                return self.alt_isler(plane_id, sonuc.get("ayrinti"))
        if tur == "pr" and str(sonuc.get("ayrinti", "")).startswith("https://github.com/"):
            self.baglanti(plane_id, sonuc["ayrinti"], "PR")
        self.yorum(plane_id, sonuc_html(sonuc, hesap))
        self.durum_yap(plane_id, sonuc_durumu(tur))
