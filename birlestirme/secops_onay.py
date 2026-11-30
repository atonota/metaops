#!/usr/bin/env python3
"""Write or check the SecOps approval of a pull request commit.

SecOps writes the `secops/approval` commit status on the exact commit it reviewed.
A commit status belongs to one commit only, so a commit pushed later does not
inherit an old approval. An approval also puts the `secops-onay` label on the
pull request. A rejection removes that label. The decision script asks for both.

Usage:
  secops_onay.py <owner/repo> --pr N --commit SHA --sonuc onay|ret --kanit URL
  secops_onay.py <owner/repo> --pr N --denetle [--json]

Needs the gh CLI. Set SECOPS_ONAY_GH to use another gh binary (tests do this).
Only the Python standard library is used.
"""
import argparse
import json
import os
import re
import subprocess
import sys

CONTEXT = "secops/approval"
LABEL = "secops-onay"
STATES = {"onay": "success", "ret": "failure"}
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
SHA = re.compile(r"[0-9a-f]{40}")
BRANCH = re.compile(r"[A-Za-z0-9._/-]+")
# GitHub cuts a status description at 140 characters. A cut text would not match.
DESCRIPTION_LIMIT = 140


class Hata(Exception):
    """A refusal or a failed call."""


def description(number, base):
    """Ties the approval to one pull request and one target branch. pr_karar.py expects this exact text."""
    return "SecOps onayı: PR #%d, hedef %s" % (number, base)


def gh_api(path, method="GET", fields=None):
    cmd = [os.environ.get("SECOPS_ONAY_GH") or "gh", "api", "-X", method, path,
           "-H", "Accept: application/vnd.github+json"]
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
    if not REPO.fullmatch(repo or ""):
        raise Hata("Depo adı <sahip>/<depo> biçiminde olmalı: %r" % repo)


def check_sha(sha):
    sha = (sha or "").lower()
    if not SHA.fullmatch(sha):
        raise Hata("Commit kodu tam 40 onaltılık karakter olmalı. Kısa kod kabul edilmez: %r" % sha)
    return sha


def check_url(url):
    url = (url or "").strip()
    if not url:
        raise Hata("Kanıt bağlantısı yok. Durum yazılmadı. --kanit ile https bağlantısı verin.")
    if not url.startswith("https://") or len(url) <= len("https://"):
        raise Hata("Kanıt bağlantısı https:// ile başlamalı. Durum yazılmadı: %r" % url)
    return url


def pull_request(repo, number):
    """Return the newest commit, the target branch and the state of the pull request."""
    pull = gh_api("repos/%s/pulls/%d" % (repo, number))
    try:
        head, base, state = pull["head"]["sha"], pull["base"]["ref"], pull["state"]
    except (KeyError, TypeError):
        raise Hata("PR #%d okunamadı." % number)
    if not isinstance(head, str) or not SHA.fullmatch(head):
        raise Hata("PR #%d için son commit okunamadı." % number)
    if not isinstance(base, str) or not BRANCH.fullmatch(base) or len(description(number, base)) > DESCRIPTION_LIMIT:
        raise Hata("PR #%d için hedef dalın adı kullanılamıyor. Durum yazılmadı." % number)
    return head, base, state


def remove_label(repo, number):
    """Take the approval label off the pull request. Return the label, or None when it was not there."""
    path = "repos/%s/issues/%d/labels" % (repo, number)
    try:
        labels = gh_api(path + "?per_page=100")
        if not isinstance(labels, list):
            raise Hata("PR #%d için etiket listesi okunamadı." % number)
        names = [item["name"] for item in labels]
        if LABEL not in names:
            return None
        gh_api("%s/%s" % (path, LABEL), method="DELETE")
    except (Hata, KeyError, TypeError) as exc:
        raise Hata("Ret durumu yazıldı. `%s` etiketi PR'dan kaldırılamadı. Etiketi elle kaldırın. Neden: %s"
                   % (LABEL, exc))
    return LABEL


def write(repo, number, commit, sonuc, kanit):
    """Write the status on the PR head. Refuse when the reviewed commit is not the head."""
    check_repo(repo)
    commit = check_sha(commit)
    if sonuc not in STATES:
        raise Hata("Sonuç 'onay' ya da 'ret' olmalı: %r" % sonuc)
    kanit = check_url(kanit)
    head, base, state = pull_request(repo, number)
    if state != "open":
        raise Hata("PR #%d açık değil. Durum yazılmadı." % number)
    if head != commit:
        raise Hata("PR'a yeni commit geldi. Durum yazılmadı. SecOps %s commit'ini inceledi. "
                   "PR'ın son commit'i %s." % (commit, head))
    gh_api("repos/%s/statuses/%s" % (repo, head), method="POST", fields={
        "state": STATES[sonuc], "context": CONTEXT, "target_url": kanit, "description": description(number, base),
    })
    removed = None
    if sonuc == "onay":
        gh_api("repos/%s/issues/%d/labels" % (repo, number), method="POST", fields={"labels[]": LABEL})
    else:
        # An old label must not outlive a rejection. The failure status is written first.
        removed = remove_label(repo, number)
    return {"commit": head, "context": CONTEXT, "state": STATES[sonuc], "target_url": kanit,
            "label": LABEL if sonuc == "onay" else None, "label_removed": removed}


def read(repo, number):
    """Return the secops/approval status on the PR head. `valid` follows the rule of pr_karar.py."""
    check_repo(repo)
    head, base, _ = pull_request(repo, number)
    combined = gh_api("repos/%s/commits/%s/status?per_page=100" % (repo, head))
    statuses = combined.get("statuses") if isinstance(combined, dict) else None
    if not isinstance(statuses, list) or not all(isinstance(item, dict) for item in statuses):
        raise Hata("Commit durumu okunamadı.")
    found = [item for item in statuses if item.get("context") == CONTEXT]
    complete = combined.get("sha") == head and combined.get("total_count") == len(statuses)
    one = found[0] if len(found) == 1 else {}
    return {"commit": head, "context": CONTEXT, "state": one.get("state"), "target_url": one.get("target_url"),
            "valid": bool(complete and one.get("state") == "success"
                          and one.get("description") == description(number, base))}


def main(argv=None):
    parser = argparse.ArgumentParser(description="SecOps onayını commit durumu olarak yazar ya da okur.")
    parser.add_argument("repo", help="<sahip>/<depo>")
    parser.add_argument("--pr", type=int, help="PR numarası")
    parser.add_argument("--commit", help="SecOps'un incelediği commit kodu (40 hane)")
    parser.add_argument("--sonuc", help="onay ya da ret")
    parser.add_argument("--kanit", help="Kanıt bağlantısı (https)")
    parser.add_argument("--denetle", action="store_true", help="Durumu yalnız okur")
    parser.add_argument("--json", action="store_true", help="Çıktıyı JSON yazar")
    args = parser.parse_args(argv)
    try:
        if args.pr is None:
            raise Hata("--pr ile PR numarasını verin.")
        if args.denetle:
            result = read(args.repo, args.pr)
            if args.json:
                print(json.dumps(result, ensure_ascii=False))
            else:
                print("commit: %s" % result["commit"])
                print("%s: %s" % (CONTEXT, result["state"] or "yok"))
                if result["target_url"]:
                    print("kanıt: %s" % result["target_url"])
                print("Onay bu PR için geçerli." if result["valid"] else "Onay bu PR için geçerli değil.")
            return 0 if result["valid"] else 1
        if args.commit is None or args.sonuc is None:
            raise Hata("Yazmak için --pr, --commit, --sonuc ve --kanit verin.")
        result = write(args.repo, args.pr, args.commit, args.sonuc, args.kanit)
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print("%s durumu %s olarak %s commit'ine yazıldı." % (CONTEXT, result["state"], result["commit"]))
            if result["label"]:
                print("PR'a `%s` etiketi kondu." % result["label"])
            if result["label_removed"]:
                print("`%s` etiketi PR'dan kaldırıldı." % result["label_removed"])
        return 0
    except Hata as exc:
        print("HATA: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
