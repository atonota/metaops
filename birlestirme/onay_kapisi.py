#!/usr/bin/env python3
"""The onay-kapisi CI check (AJA-7239).

A pull request that changes a K-09 path needs the SecOps approval of its
newest commit. The approval is the success `secops/approval` status that
secops_onay.py writes. The check fails when that status is missing.
A pull request outside K-09 passes.

The K-09 path list is not copied here. The check uses risky_changed_paths
and the status rule of pr_karar.py.

Usage:
  onay_kapisi.py <owner/repo> --pr N --head SHA [--base main]
Exit code 0 is green. Exit code 1 is red. Needs the gh CLI.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_karar  # noqa: E402


def check(repo, number, head, base):
    """Return (green, text)."""
    settings = pr_karar.load_settings()
    paths = pr_karar.pull_file_paths(repo, number, head)
    risky = sorted(pr_karar.risky_changed_paths(paths, repo, settings))
    if not risky:
        return True, "PR K-09 kapsamındaki bir dosyayı değiştirmiyor. SecOps onayı gerekmiyor."
    listed = ", ".join(risky[:10])
    if pr_karar.secops_status_at_head(repo, number, head, base):
        return True, "Son commit SecOps tarafından onaylı. K-09 dosyaları: %s" % listed
    return False, ("Son commit'te geçerli `%s` durumu yok. SecOps son commit'i incelemeli. "
                   "Onayı `birlestirme/secops_onay.py` yazar. K-09 dosyaları: %s"
                   % (pr_karar.SECOPS_CONTEXT, listed))


def main(argv=None):
    parser = argparse.ArgumentParser(description="K-09 dosyası değişen PR'da son commit'in SecOps onayını denetler.")
    parser.add_argument("repo", help="<sahip>/<depo>")
    parser.add_argument("--pr", type=int, required=True, help="PR numarası")
    parser.add_argument("--head", required=True, help="PR'ın son commit kodu (40 hane)")
    parser.add_argument("--base", default="main", help="PR'ın hedef dalı")
    args = parser.parse_args(argv)
    if not pr_karar.SHA.fullmatch(args.head or ""):
        print("Son commit kodu 40 haneli olmalı. Denetim kırmızı.")
        return 1
    try:
        green, text = check(args.repo, args.pr, args.head, args.base)
    except pr_karar.READ_ERRORS as exc:
        green, text = False, "GitHub okunamadı. Denetim kırmızı. Neden: %s" % exc
    print(text)
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())
