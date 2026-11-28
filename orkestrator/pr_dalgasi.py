#!/usr/bin/env python3
"""Classify open PRs of a repository for the merge wave.

Prints JSON with three lists:
  hazir      : CI green and mergeable (ask ProPR to merge)
  guncelle   : no CI result on the current base or behind (ask ProPR to update the branch)
  kirmizi    : at least one failing check (a team must fix)
Usage: pr_dalgasi.py <owner/repo> [limit]
Needs the gh CLI.
"""
import json
import subprocess
import sys


def gh(*args):
    for deneme in range(3):
        p = subprocess.run(["gh", *args], capture_output=True, text=True)
        if p.returncode == 0:
            return json.loads(p.stdout)
    raise SystemExit("gh hata: " + p.stderr[:300])


def main():
    repo = sys.argv[1]
    limit = sys.argv[2] if len(sys.argv) > 2 else "200"
    prs = gh("pr", "list", "-R", repo, "--state", "open", "-L", limit, "--json",
             "number,title,headRefOid,mergeStateStatus,mergeable,isDraft,statusCheckRollup")
    out = {"hazir": [], "guncelle": [], "kirmizi": [], "cakisma": [], "taslak": []}
    for p in prs:
        kayit = {"no": p["number"], "head": p["headRefOid"], "baslik": p["title"][:70],
                 }
        if p.get("isDraft"):
            out["taslak"].append(kayit)
            continue
        checks = p.get("statusCheckRollup") or []
        basarisiz = [c.get("name") for c in checks if (c.get("conclusion") or "") in ("FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED")]
        bekleyen = [c.get("name") for c in checks if (c.get("status") or "") in ("IN_PROGRESS", "QUEUED", "PENDING")]
        btest = [c for c in checks if c.get("name") == "build-and-test"]
        if p.get("mergeable") == "CONFLICTING" or p.get("mergeStateStatus") == "DIRTY":
            out["cakisma"].append(kayit)
        elif basarisiz:
            kayit["basarisiz"] = basarisiz
            out["kirmizi"].append(kayit)
        elif bekleyen:
            continue
        elif p.get("mergeStateStatus") == "CLEAN" and btest and btest[0].get("conclusion") == "SUCCESS":
            out["hazir"].append(kayit)
        else:
            kayit["durum"] = p.get("mergeStateStatus")
            out["guncelle"].append(kayit)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
