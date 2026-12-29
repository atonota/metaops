"""One observer on b3d. Only timing and PR metadata may reach TaskX."""
import asyncio
import fcntl
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from temporalio.client import Client
from temporalio.exceptions import TemporalError
from temporalio.service import RPCError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plane
import pr_veri

import izle

ALAN = ("number,url,state,headRefName,headRefOid,baseRefName,author,isCrossRepository,"
        "isDraft,labels,mergeable,statusCheckRollup,createdAt,commits")
KOK = Path("/durum")
DOSYA = KOK / "kayit.json"


def yaz(yol, veri):
    tmp = yol.with_suffix(".tmp")
    with tmp.open("w") as f:
        json.dump(veri, f)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(yol)


async def sorgu(ad, port):
    c = await Client.connect(f"{os.environ['TQ_IP']}:{port}", namespace="agentix")
    return await c.get_workflow_handle("agentix-plane-" + ad).query("durum")


def gonder(*args):
    subprocess.run(["gh", *args], capture_output=True, timeout=30, check=True)


def oku(url):
    return plane._gh_json("pr", "view", url, "--json", ALAN)


def liste(depo):
    args = ["pr", "list", "-R", depo, "--state", "open", "--json"]
    prs = plane._gh_json(*args, ALAN, "--limit", "40")
    if prs is None:
        raise ConnectionError("GitHub")
    if len(prs) == 40:
        gorulen = {p["number"] for p in prs}
        tum = plane._gh_json(*args, "number,url,headRefName", "--limit", "500")
        if tum is None:
            raise ConnectionError("GitHub")
        for p in tum:
            if p["number"] not in gorulen and p["headRefName"].startswith("task/"):
                pr = oku(p["url"])
                if pr:
                    prs.append(pr)
    return prs


def yedek(depo, aktif, biten, now):
    """Two REST reads during a GraphQL outage. Never infer a final result or trigger repair."""
    root = f"repos/{depo}"
    prs = plane._gh_json("api", root + "/pulls?state=open&per_page=100")
    if not isinstance(prs, list) or len(prs) == 100:
        raise ConnectionError(depo)
    runs = plane._gh_json("api", root + "/actions/runs?event=pull_request&per_page=100")
    if not isinstance(runs, dict) or not isinstance(runs.get("workflow_runs"), list):
        raise ConnectionError(depo)
    tarihler = {}
    for r in runs["workflow_runs"]:
        c = r.get("head_commit") or {}
        if ((r.get("head_repository") or {}).get("full_name") == depo
                and r["status"] in {"queued", "pending", "in_progress", "requested", "waiting"}
                and c.get("id") == r["head_sha"] and c.get("timestamp")):
            tarihler[r["head_branch"], r["head_sha"]] = c["timestamp"]
    sonuc = {k: izle.olc(None, t, now) for k, t in aktif.items()}
    for pr in prs:
        h = pr["head"]
        k = izle.kimlik({"headRefName": h["ref"], "baseRefName": pr["base"]["ref"],
                            "isCrossRepository": (h["repo"] or {}).get("full_name") != depo,
                            "author": pr["user"], "url": pr["html_url"]}, depo)
        if pr["state"] != "open" or not k:
            continue
        sonuc.pop(k, None)
        tarih = tarihler.get((h["ref"], h["sha"]))
        if not tarih:
            continue
        basim = max(izle.zaman(pr["created_at"]), izle.zaman(tarih))
        ilk = aktif.get(k, biten.get(k, {}).get("basladi_sn"))
        if ilk is not None and ilk > basim:
            if k in aktif:
                sonuc[k] = izle.olc(None, ilk, now)
            continue
        sonuc[k] = {"kodlama_sn": basim-ilk if ilk is not None else None,
                        "test_bekleme_sn": max(0, now-basim), "asama": "test"}
    return sonuc


def proje(ad, kuyruklar, veri, uygula):
    onek, depo = plane.URUNLER[ad]
    isler, aktif, ids, biten = {}, {}, {}, {}
    for q in kuyruklar:
        for x in q["calisan_ayrinti"]:
            aktif[x["kimlik"]] = izle.zaman(x["basladi"])
        for k, v in q["sonuclar"].items():
            if v.get("plane_id"):
                ids[k] = v["plane_id"]
            if v.get("bitti") and v.get("tur") == "pr" and v.get("bitti") > biten.get(k, {}).get("bitti", ""):
                biten[k] = v
    now = int(time.time())
    for k, t in aktif.items():
        isler[k] = izle.olc(None, t, now)
    p = None
    onceki = dict(veri.setdefault("acik", {}).get(ad, {}))
    acik = {}
    try:
        prs = liste(depo)
    except ConnectionError:
        print("salt okunur REST", ad, flush=True)
        return yedek(depo, aktif, biten, now)
    for pr in prs:
        k = izle.kimlik(pr, depo)
        if not k:
            continue
        acik[k] = pr["url"]
        eski = biten.get(k, {})
        basla = aktif.get(k, eski.get("basladi_sn"))
        bitis = izle.zaman(eski["bitti"]) if k not in aktif and eski else None
        isler[k] = izle.olc(pr, basla, now, bitis)
        if uygula and k not in aktif and eski:
            try:
                izle.etiket(pr, eski, depo, gonder, veri.setdefault("etiket", {}), lambda: yaz(DOSYA, veri))
            except subprocess.SubprocessError:
                print("etiket", k, "yeniden denenecek", flush=True)
        if k in aktif or not izle.duzelt(pr, veri["deneme"].get(pr["url"], [])):
            continue
        if not uygula:
            print("aday", k, pr["number"], flush=True)
            continue
        if p is None:
            p = plane.ortamdan(ad)
        if k not in ids and k not in veri["bulunan"]:
            for i in p.isler():
                anahtar = i.get("external_id") or f"{onek}-P{i['sequence_id']}"
                veri["bulunan"][anahtar] = i["id"]
        uid = ids.get(k) or veri["bulunan"].get(k)
        if uid and izle.geri_ver(p, uid, pr, oku, veri["deneme"], lambda: yaz(DOSYA, veri)):
            print("duzeltme", k, pr["number"], flush=True)
    if uygula:
        # A PR might open and close entirely between two scans.
        sonlar = veri.setdefault("sonlar", {})
        for k, kayit in biten.items():
            url = kayit.get("ayrinti", "")
            if (kayit["bitti"] > sonlar.get(k, "") and isinstance(url, str)
                    and url.startswith(f"https://github.com/{depo}/pull/")
                    and url.split("/")[-1].isdigit()):
                if ad in veri.get("ilk", {}) or izle.zaman(kayit["bitti"]) > now - 600:
                    onceki[k] = url
                sonlar[k] = kayit["bitti"]
        for k, url in onceki.items():
            if k in acik:
                continue
            son = oku(url)
            if not son or izle.kimlik(son, depo) != k or son["state"] not in ("CLOSED", "MERGED"):
                acik[k] = url
                continue
            # Wake each workflow after the one minute worker cache has expired.
            veri.setdefault("uyandir", {}).setdefault(ad, int(time.time()) + 65)
        veri["acik"][ad] = acik
        veri.setdefault("ilk", {})[ad] = True
    return isler


async def uyandir(ad, port):
    c = await Client.connect(f"{os.environ['TQ_IP']}:{port}", namespace="agentix")
    await c.get_workflow_handle("agentix-plane-" + ad).signal("yenile")


async def tur(veri, uygula):
    tum = {}
    for ad in plane.URUNLER:
        try:
            portlar = range(7233, 7239) if ad == "corecore" else [7233]
            sonuc = await asyncio.gather(*(asyncio.wait_for(sorgu(ad, n), 15) for n in portlar),
                                         return_exceptions=True)
            kuyruklar = [q for q in sonuc if isinstance(q, dict)]
            tam = len(kuyruklar) == len(portlar)
            if not tam:
                print("eksik", ad, len(kuyruklar), flush=True)
            if ad == "corecore" and uygula:
                acik = [(n + 1) % 6 for n, q in enumerate(sonuc)
                        if isinstance(q, dict) and not q.get("duraklatma_nedeni") and not q.get("durdur_istendi")
                        and Path(f"/hazir/t{n+1}-corecore").is_file()]
                yaz(Path("/sure/paylar.json"), acik)
            yetki = uygula and tam and os.environ.get("TQ_ONAR") == "1"
            tum.update(await asyncio.to_thread(proje, ad, kuyruklar, veri, yetki))
            bekle = veri.get("uyandir", {}).get(ad)
            if yetki and bekle and time.time() >= bekle:
                await asyncio.wait_for(asyncio.gather(*(uyandir(ad, n) for n in portlar)), 20)
                del veri["uyandir"][ad]
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, TemporalError, RPCError) as exc:
            print("okunamadi", ad, type(exc).__name__, flush=True)
    if uygula:
        yaz(DOSYA, veri)
        yaz(Path("/sure/sureler.json"), {"surum": 1, "gorevler": tum})
    print("olcum", len(tum), "kodlama", sum(i["kodlama_sn"] is not None for i in tum.values()),
          "test", sum(i["test_bekleme_sn"] is not None for i in tum.values()), flush=True)


async def main():
    with (KOK / "kilit").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        veri = json.loads(DOSYA.read_text()) if DOSYA.exists() else {"deneme": {}, "bulunan": {}}
        while True:
            await tur(veri, "--once" not in sys.argv)
            if "--once" in sys.argv:
                return
            try:
                await asyncio.to_thread(pr_veri.guncelle, yaz)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                print("pr_veri", type(exc).__name__, flush=True)
            await asyncio.sleep(60)


if __name__ == "__main__":
    asyncio.run(main())
