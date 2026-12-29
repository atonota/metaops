"""Inspect the current PR revision. Never merge it or change the check outcome."""
from datetime import datetime

import plane
import urun


def zaman(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def kimlik(pr, depo):
    dal = pr["headRefName"]
    k = dal.removeprefix("task/").upper()
    try:
        if (dal == "task/" + k.lower() and urun.depo(k) == depo
                and urun.pr_adresi(k, pr["url"]) and pr["baseRefName"] == "main"
                and not pr["isCrossRepository"] and pr["author"]["login"] == "karacaismail"):
            return k
    except (ValueError, TypeError, KeyError):
        pass
    return None


def bitti(c):
    return c.get("status") == "COMPLETED" or c.get("state") in ("SUCCESS", "FAILURE", "ERROR")


def duzelt(pr, once):
    if (not kimlik(pr, pr["url"].removeprefix("https://github.com/").split("/pull/")[0])
            or pr["state"] != "OPEN" or pr["isDraft"] or len(once) >= 3 or pr["headRefOid"] in once
            or "propr" not in {x["name"] for x in pr["labels"]}):
        return False
    checks = pr["statusCheckRollup"]
    if not all(map(bitti, checks)):
        return False
    return pr["mergeable"] == "CONFLICTING" or any(
        c.get("conclusion", c.get("state")) in ("FAILURE", "ERROR") for c in checks
    )


def olc(pr, basla, simdi, bitti_sn=None):
    """Measure this attempt only. Do not count merge approval as waiting for tests."""
    if not pr:
        return dict(kodlama_sn=max(0, simdi - basla), test_bekleme_sn=None, asama="kodlama")
    basim = zaman(pr["createdAt"])
    for c in pr["commits"]:
        if c["oid"] == pr["headRefOid"]:
            basim = max(basim, zaman(c["committedDate"]))
    if basla is not None and basla > basim:
        return dict(kodlama_sn=max(0, (bitti_sn or simdi) - basla), test_bekleme_sn=None, asama="duzeltme")
    checks = pr["statusCheckRollup"]
    tamam = bool(checks) and all(map(bitti, checks))
    son = [zaman(c["completedAt"]) for c in checks if c.get("completedAt")]
    bekleme = None
    if tamam and son:
        bekleme = max(0, max(son) - basim)
    elif checks and not tamam:
        bekleme = max(0, simdi - basim)
    asama = "birlesme" if tamam else "test"
    if duzelt(pr, []):
        asama = "duzeltme"
    return dict(kodlama_sn=basim-basla if basla is not None else None, test_bekleme_sn=bekleme, asama=asama)


def geri_ver(p, uid, pr, oku, denemeler, kaydet):
    """Only the waiting Plane item and the exact same open PR may move to Todo."""
    url = pr["url"]
    once = denemeler.get(url, [])
    k = kimlik(pr, plane.URUNLER[p.ad][1])
    if not k or not duzelt(pr, once):
        return False
    d = p.durumlar()
    yol = f"{p.yol}/issues/{uid}/"
    is_ = p.istek("GET", yol)
    pending = url + "/pending"
    item = denemeler.get(pending)
    if item:
        if (item["uid"] != uid or item["rev"] != is_["updated_at"]
                or is_["state"] != d[plane.BIRLESECEK]):
            once = [*once, item["sha"]]
            denemeler[url] = once
        del denemeler[pending]
        kaydet()
        if not duzelt(pr, once):
            return False
    if (is_["state"] != d[plane.BIRLESECEK] or is_["id"] != uid
            or is_.get("archived_at") or is_.get("deleted_at") or is_.get("is_draft")
            or (is_.get("external_id") or f"{k.split('-')[0]}-P{is_['sequence_id']}") != k):
        return False
    yeni = oku(url)
    if (not yeni or yeni["url"] != url or yeni["headRefOid"] != pr["headRefOid"]
            or yeni["headRefName"] != pr["headRefName"] or not duzelt(yeni, once)):
        return False
    son = p.istek("GET", yol)
    if son["state"] != is_["state"] or son["updated_at"] != is_["updated_at"]:
        return False
    # Reserve the exact revision before the write. A lost response cannot
    # cause a second repair. Retry only after checking the original revision.
    denemeler[pending] = dict(uid=uid, rev=is_["updated_at"], sha=pr["headRefOid"])
    kaydet()
    p.durum_yap(uid, plane.ALINACAK)
    denemeler[url] = [*once, pr["headRefOid"]]
    del denemeler[pending]
    kaydet()
    p.yorum(uid, plane.aciklama_html(f"PR {pr['number']} için aynı dalda düzeltme gerekiyor. Deneme {len(once)+1}."))
    return True


def etiket(pr, kayit, depo, gonder, yapilan, kaydet):
    """Recover missing labels only for the exact worker-validated revision."""
    import re

    sha, url = pr["headRefOid"], pr["url"]
    if (not kimlik(pr, depo) or kayit.get("surum") != sha or kayit.get("ayrinti") != url
            or pr["state"] != "OPEN" or pr["isDraft"]):
        return
    oto = kayit.get("otomatik") and depo in {"atonota/corecore", "atonota/idpass"}
    eksik = ({"propr", "auto-merge"} if oto else {"propr"}) - {l["name"] for l in pr["labels"]}
    if eksik:
        if kayit.get("etiket") is False and yapilan.get(url) != sha:
            gonder("pr", "edit", url, "--add-label", ",".join(sorted(eksik)))
            yapilan[url] = sha
            kaydet()
        return
    if not oto:
        return
    late = kayit.get("gec_etiket") or yapilan.get(url) == sha
    job = "build-and-test"
    if depo == "atonota/idpass":
        # IDPass has no aggregate. Its metadata job does not run product tests.
        job = "tur-denetimi / tur-denetimi"
        checks = pr["statusCheckRollup"]
        late = late or (checks and kayit.get("bitti") and all(
            c.get("completedAt") and zaman(c["completedAt"]) < zaman(kayit["bitti"]) for c in checks))
    key = url + "/aggregate"
    if not late or yapilan.get(key) == sha:
        return
    for c in pr["statusCheckRollup"]:
        if c.get("name") != job or c.get("conclusion") != "SUCCESS":
            continue
        m = re.fullmatch(r"https://github\.com/" + re.escape(depo) + r"/actions/runs/\d+/job/(\d+)",
                         c.get("detailsUrl", ""))
        if m:
            gonder("api", "--method", "POST", f"repos/{depo}/actions/jobs/{m[1]}/rerun")
            yapilan[key] = sha
            kaydet()
            return
