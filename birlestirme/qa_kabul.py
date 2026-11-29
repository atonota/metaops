#!/usr/bin/env python3
"""Write or check the QA acceptance status of a pull request commit.

QA writes the `qa/acceptance` commit status on the exact commit it tested.
A commit status belongs to one commit only, so a new push to the pull request
does not inherit an old acceptance.

Usage:
  qa_kabul.py <owner/repo> --pr N --commit SHA --sonuc kabul|ret --kanit URL
  qa_kabul.py <owner/repo> --pr N --denetle [--json]
  qa_kabul.py <owner/repo> --commit SHA --denetle [--json]

Needs the gh CLI. Set QA_KABUL_GH to use another gh binary (tests do this).
Only the Python standard library is used.
"""
import argparse
import json
import os
import re
import subprocess
import sys

CONTEXT = "qa/acceptance"
STATES = {"kabul": "success", "ret": "failure"}
DESCRIPTIONS = {"kabul": "QA kabul etti", "ret": "QA reddetti"}
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA = re.compile(r"^[0-9a-fA-F]{7,40}$")


class Hata(Exception):
    """A refusal. Nothing was written."""


def gh_binary():
    return os.environ.get("QA_KABUL_GH") or "gh"


def gh_api(path, method="GET", fields=None):
    cmd = [gh_binary(), "api", "-X", method, path, "-H", "Accept: application/vnd.github+json"]
    for key, value in (fields or {}).items():
        cmd += ["-f", "%s=%s" % (key, value)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise Hata("gh api %s başarısız oldu: %s" % (path, (proc.stderr or proc.stdout).strip()))
    try:
        return json.loads(proc.stdout or "{}")
    except ValueError:
        raise Hata("gh api %s geçersiz yanıt verdi." % path)


def check_repo(repo):
    if not REPO.match(repo or ""):
        raise Hata("Depo adı <sahip>/<depo> biçiminde olmalı: %r" % repo)


def check_sha(sha):
    if not SHA.match(sha or ""):
        raise Hata("Commit kodu 7 ile 40 arasında onaltılık karakter olmalı: %r" % sha)
    return sha.lower()


def check_url(url):
    url = (url or "").strip()
    if not url:
        raise Hata("Kanıt bağlantısı yok. Durum yazılmadı. --kanit ile https bağlantısı verin.")
    if not url.startswith("https://") or len(url) <= len("https://"):
        raise Hata("Kanıt bağlantısı https:// ile başlamalı. Durum yazılmadı: %r" % url)
    return url


def pr_head(repo, number):
    pull = gh_api("repos/%s/pulls/%d" % (repo, number))
    head = ((pull.get("head") or {}).get("sha") or "").lower()
    if not SHA.match(head):
        raise Hata("PR #%d için son commit okunamadı." % number)
    return head


def write(repo, number, commit, sonuc, kanit):
    """Write the status on the PR head. Refuse when the tested commit is not the head."""
    check_repo(repo)
    commit = check_sha(commit)
    if sonuc not in STATES:
        raise Hata("Sonuç 'kabul' ya da 'ret' olmalı: %r" % sonuc)
    kanit = check_url(kanit)
    head = pr_head(repo, number)
    if not head.startswith(commit):
        raise Hata("PR'a yeni commit geldi. Durum yazılmadı. QA %s commit'ini denedi. PR'ın son commit'i %s." % (commit, head))
    gh_api("repos/%s/statuses/%s" % (repo, head), method="POST", fields={
        "state": STATES[sonuc], "context": CONTEXT, "target_url": kanit, "description": DESCRIPTIONS[sonuc],
    })
    return {"commit": head, "context": CONTEXT, "state": STATES[sonuc], "target_url": kanit}


def read(repo, number=None, commit=None):
    """Return the latest qa/acceptance status on the PR head or on the given commit."""
    check_repo(repo)
    if commit:
        sha = check_sha(commit)
    elif number is not None:
        sha = pr_head(repo, number)
    else:
        raise Hata("--denetle için --pr ya da --commit verin.")
    combined = gh_api("repos/%s/commits/%s/status" % (repo, sha))
    sha = (combined.get("sha") or sha).lower()
    # The combined status lists the latest status per context.
    found = next((s for s in combined.get("statuses") or [] if s.get("context") == CONTEXT), None)
    return {"commit": sha, "context": CONTEXT,
            "state": found.get("state") if found else None,
            "target_url": found.get("target_url") if found else None}


def main(argv=None):
    parser = argparse.ArgumentParser(description="QA kabulünü commit durumu olarak yazar ya da okur.")
    parser.add_argument("repo", help="<sahip>/<depo>")
    parser.add_argument("--pr", type=int, help="PR numarası")
    parser.add_argument("--commit", help="QA'nın denediği commit kodu")
    parser.add_argument("--sonuc", help="kabul ya da ret")
    parser.add_argument("--kanit", help="Kanıt bağlantısı (https)")
    parser.add_argument("--denetle", action="store_true", help="Durumu yalnız okur")
    parser.add_argument("--json", action="store_true", help="Çıktıyı JSON yazar")
    args = parser.parse_args(argv)
    try:
        if args.denetle:
            result = read(args.repo, args.pr, args.commit)
            if args.json:
                print(json.dumps(result, ensure_ascii=False))
            else:
                print("commit: %s" % result["commit"])
                print("%s: %s" % (CONTEXT, result["state"] or "yok"))
                if result["target_url"]:
                    print("kanıt: %s" % result["target_url"])
            return 0 if result["state"] == "success" else 1
        if args.pr is None or not args.commit or args.sonuc is None:
            raise Hata("Yazmak için --pr, --commit, --sonuc ve --kanit verin.")
        if args.kanit is None:
            check_url(None)
        result = write(args.repo, args.pr, args.commit, args.sonuc, args.kanit)
        print(json.dumps(result, ensure_ascii=False) if args.json else
              "%s durumu %s olarak %s commit'ine yazıldı." % (CONTEXT, result["state"], result["commit"]))
        return 0
    except Hata as exc:
        print("HATA: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
