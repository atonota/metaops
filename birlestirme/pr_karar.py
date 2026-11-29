#!/usr/bin/env python3
"""Decide the next step for pull requests from the approved rule table.

For every open pull request the script returns exactly one decision: the rule
that matched, the work to do and the role that does it. It never returns
"ask the user". The rules live in kurallar.json next to this file.

Usage:
  pr_karar.py <owner/repo> [--pr N] [--json]
  pr_karar.py denetim --commits <commits.json> [--mode rapor|durdur]
Needs the gh CLI. The script only reads from GitHub and from the local ProPR API.
"""
import argparse
import collections
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_FILE = os.environ.get("BIRLESTIRME_KURALLARI", os.path.join(HERE, "kurallar.json"))
PROPR_API = os.environ.get("PROPR_API", "http://localhost:4000/api")

FAILED = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"}
PENDING = {"IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED"}
MERGED_PULL_REQUEST = re.compile(r"^Merge pull request #\d+")
BASE_UPDATE = re.compile(r"^(Merge (remote-tracking )?branch '(origin/)?main'|Birleştir: origin/main)")


def load_settings(path=RULES_FILE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["settings"]


def path_matches(path, globs):
    for glob in globs:
        root = glob[:-3] if glob.endswith("/**") else glob
        if path == root or path.startswith(root + "/") or fnmatch.fnmatch(path, glob):
            return True
    return False


def forbidden_line(message, patterns):
    for line in message.splitlines():
        for pattern in patterns:
            if re.search(pattern, line.strip(), re.I):
                return line.strip()
    return None


def decision(rule, action, owner, **extra):
    result = {"rule": rule, "action": action, "owner": owner}
    result.update(extra)
    return result


AUDIT_MODES = ("rapor", "durdur")


def commit_violations(commits, settings):
    """Every K-07 and K-08 violation, K-07 first. decide() and the audit both use this code."""
    found = []
    for commit in commits:
        line = forbidden_line(commit.get("message") or "", settings["forbidden_commit_line_patterns"])
        if line:
            found.append(decision("K-07", "Yazar commit mesajındaki yasak satırı siler ve dalı --force-with-lease ile gönderir.", "Geliştirici",
                                  commit=(commit.get("oid") or "")[:8], line=line))
    for commit in commits:
        oid = (commit.get("oid") or "")[:8]
        emails = set(commit.get("author_emails") or [])
        if emails and emails != {settings["allowed_author_email"]}:
            found.append(decision("K-08", "Yazar commit kimliğini düzeltir. Commit başka bir kişinin korunan işiyse PR RTE'ye gider.", "Geliştirici",
                                  commit=oid))
            continue
        committer = commit.get("committer_email")
        if committer and committer != settings["allowed_author_email"]:
            # GitHub writes itself as committer. That is accepted only on the merge commit of a pull request.
            if commit.get("committer_name") == "GitHub" and MERGED_PULL_REQUEST.match(commit.get("message") or ""):
                continue
            if commit.get("committer_name") == "GitHub":
                found.append(decision("K-08", "Bu commit GitHub'ın dal güncelleme düğmesiyle oluştu. Yazar commit'i yerelde yeniden oluşturur. Kod aynı kalırsa kabul düşmez.",
                                      "Geliştirici", commit=oid))
            else:
                found.append(decision("K-08", "Yazar commit'in committer kimliğini düzeltir.", "Geliştirici", commit=oid))
    return found


def commit_from_api(c):
    """One commit from the GitHub REST list, in the shape the rules read."""
    commit = c.get("commit") or {}
    author = commit.get("author") or {}
    committer = commit.get("committer") or {}
    return {"oid": c.get("sha") or "", "message": commit.get("message") or "",
            "author_emails": [author.get("email")], "committer_email": committer.get("email"),
            "committer_name": committer.get("name"), "committed_at": committer.get("date")}


def read_commit_pages(path):
    """`gh api --paginate` writes one JSON array per page. Join the pages into one list."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    decoder, pos, commits = json.JSONDecoder(), 0, []
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            return commits
        page, pos = decoder.raw_decode(text, pos)
        commits.extend(page if isinstance(page, list) else [page])


def audit(commits_path, mode):
    """Print K-07 and K-08 violations. Return 1 only in "durdur" mode with a violation."""
    settings = load_settings()
    mode = mode or settings.get("commit_audit_mode")
    if mode not in AUDIT_MODES:
        raise SystemExit("Bilinmeyen kip: %r. Kip \"rapor\" ya da \"durdur\" olur." % mode)
    commits = [commit_from_api(c) for c in read_commit_pages(commits_path)]
    found = commit_violations(commits, settings)
    level = "error" if mode == "durdur" else "warning"
    print("Kimlik ve mesaj denetimi. Kip: %s. %d commit denetlendi." % (mode, len(commits)))
    for v in found:
        detail = " Satır: %s" % v["line"] if v.get("line") else ""
        print("::%s title=%s::Commit %s. %s%s" % (level, v["rule"], v["commit"], v["action"], detail))
    if not found:
        print("İhlal yok.")
        return 0
    print("%d ihlal bulundu." % len(found))
    if mode == "durdur":
        return 1
    print("Kip \"rapor\" olduğu için PR durdurulmadı.")
    return 0


def decide(pr, settings, main_ci_red=False):
    """Return the single decision for one pull request. The first matching rule wins.

    `pr` is a plain dict: repo, number, head, is_draft, mergeable, merge_state,
    labels, checks, paths, commits, approval_labelled_at, propr_verdict.
    """
    labels = set(pr.get("labels") or [])
    checks = pr.get("checks") or []
    paths = pr.get("paths") or []
    commits = pr.get("commits") or []

    if pr.get("is_draft"):
        return decision("K-01", "Beklenir. Yazar taslağı bitirir.", "Geliştirici")
    if pr.get("mergeable") == "CONFLICTING" or pr.get("merge_state") == "DIRTY":
        return decision("K-02", "Yazar çakışmayı yerelde `git merge origin/main` ile çözer ve gönderir. ProPR çakışma çözmez.", "Geliştirici")
    red = sorted({c.get("name") or "?" for c in checks if (c.get("conclusion") or "") in FAILED})
    if red:
        return decision("K-03", "Yazar kırmızı denetimi aynı dalda düzeltir.", "Geliştirici", checks=red)
    if any((c.get("status") or "") in PENDING for c in checks):
        return decision("K-04", "Beklenir. Denetim sürüyor.", "Kimse")
    if pr.get("merge_state") in ("BEHIND", "BLOCKED") or not checks:
        return decision("K-05", "Dal yerelde güncel main ile birleştirilir ve GitHub'a gönderilir.", "Geliştirici ya da Committer",
                        limit="Bir depoda aynı anda en çok %d dal güncellenir." % settings["max_branch_updates_per_repository"])
    if pr.get("merge_state") == "UNKNOWN" or pr.get("mergeable") == "UNKNOWN":
        return decision("K-06", "Betik 10 dakika sonra yeniden çalıştırılır. Üçüncü denemede PR RTE'ye gider.", "Kimse, sonra RTE")
    violations = commit_violations(commits, settings)
    if violations:
        return violations[0]
    risky = sorted(p for p in paths if path_matches(p, settings["risky_paths"]))
    if risky and settings["security_label"] not in labels:
        return decision("K-09", "SecOps PR'ı inceler. Uygunsa `%s` etiketini koyar." % settings["security_label"], "SecOps", paths=risky[:5])
    if settings["approval_label"] not in labels:
        return decision("K-10", "QA PR'ı dener. QA geçerse Committer inceler ve `%s` etiketini koyar." % settings["approval_label"], "QA, sonra Committer")
    labelled_at = pr.get("approval_labelled_at") or ""
    later = [c for c in commits if (c.get("committed_at") or "") > labelled_at and not BASE_UPDATE.match(c.get("message") or "")]
    if labelled_at and later:
        return decision("K-11", "Kabul düştü. QA ve Committer yeni commit'i yeniden kabul eder.", "QA, sonra Committer",
                        commit=(later[-1].get("oid") or "")[:8])

    merge_command = "gh pr merge %s -R %s --merge --match-head-commit %s" % (pr["number"], pr["repo"], pr.get("head") or "")
    in_propr = pr["repo"] in settings["propr_repositories"]
    protected = any(path_matches(p, settings["propr_protected_paths"]) for p in paths)
    if in_propr and not protected and pr.get("propr_verdict") not in (None, "ready", "unavailable"):
        return decision("K-12", "Yazar ProPR'ın yazdığı nedeni giderir.", "Geliştirici", propr_verdict=pr.get("propr_verdict"))
    restores = bool(pr.get("restores_green_main"))
    if main_ci_red and not restores:
        return decision("K-16", "Beklenir. main dalının CI'ı kırmızı. Committer geri alma PR'ı açar.", "Committer")
    # K-16 must not stop the one pull request that returns main to its last green content.
    note = "main dalı kırmızı. Bu PR main dalını son yeşil içeriğe döndürür. " if main_ci_red else ""
    if not in_propr or protected:
        return decision("K-14", note + "Committer PR'ı gh ile birleştirir.", "Committer", command=merge_command)
    if settings.get("propr_merge_access") != "ready":
        return decision("K-15", note + "Committer PR'ı gh ile birleştirir. ProPR'ın birleştirme erişimi henüz bağlı değil.", "Committer", command=merge_command)
    return decision("K-13", note + "Committer birleştirmeyi ProPR'a yaptırır.", "Committer", tool="ProPR")


# ---- Reading the real state. Everything below talks to gh or ProPR. ----

def gh(*args):
    last = None
    for _ in range(3):
        last = subprocess.run(["gh", *args], capture_output=True, text=True)
        if last.returncode == 0:
            return json.loads(last.stdout or "null")
    raise SystemExit("gh hata verdi: " + last.stderr[:300])


def gh_token():
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()


def propr_verdict(repo, number, token):
    request = urllib.request.Request("%s/pull-requests/%s/readiness?repository=%s" % (PROPR_API, number, repo),
                                     headers={"Authorization": "Bearer " + token})
    try:
        return json.load(urllib.request.urlopen(request, timeout=30)).get("verdict")
    except Exception:
        return "unavailable"


def label_time(repo, number, label):
    events = gh("api", "repos/%s/issues/%s/events" % (repo, number), "--paginate")
    times = [e["created_at"] for e in events if e.get("event") == "labeled" and (e.get("label") or {}).get("name") == label]
    return max(times) if times else None


def main_is_red(repo):
    runs = gh("api", "repos/%s/actions/runs?branch=main&status=completed&per_page=1" % repo)
    latest = (runs.get("workflow_runs") or [None])[0]
    return bool(latest) and latest.get("conclusion") == "failure"


BAD_RUN = {"failure", "cancelled", "timed_out", "startup_failure", "action_required"}


def last_green_main_sha(runs):
    """Newest main commit whose completed runs include a success and no failed or cancelled run."""
    by_commit = {}
    for run in runs:
        by_commit.setdefault(run.get("head_sha"), []).append(run.get("conclusion"))
    for sha, conclusions in by_commit.items():
        if sha and "success" in conclusions and not BAD_RUN.intersection(conclusions):
            return sha
    return None


def tree_of(repo, sha):
    return (gh("api", "repos/%s/git/commits/%s" % (repo, sha)).get("tree") or {}).get("sha")


def last_green_main_tree(repo):
    runs = gh("api", "repos/%s/actions/runs?branch=main&status=completed&per_page=40" % repo).get("workflow_runs") or []
    sha = last_green_main_sha(runs)
    return tree_of(repo, sha) if sha else None


def restores_green_main(repo, head, green_tree):
    """True when merging this head leaves main with exactly the last green content."""
    if not green_tree or tree_of(repo, head) != green_tree:
        return False
    # The head must already contain main. Otherwise the merge result differs from the head.
    return gh("api", "repos/%s/compare/main...%s" % (repo, head)).get("behind_by") == 0


def normalize(repo, raw, settings, token):
    labels = [l["name"] for l in raw["labels"]]
    # The REST list carries the committer. `gh pr view --json commits` does not.
    commits = gh("api", "repos/%s/pulls/%s/commits" % (repo, raw["number"]), "--paginate")
    pr = {
        "repo": repo, "number": raw["number"], "title": raw["title"], "head": raw["headRefOid"],
        "is_draft": raw["isDraft"], "mergeable": raw["mergeable"], "merge_state": raw["mergeStateStatus"],
        "labels": labels, "checks": raw.get("statusCheckRollup") or [],
        "paths": [f["path"] for f in raw.get("files") or []],
        "commits": [commit_from_api(c) for c in commits],
        "approval_labelled_at": None, "propr_verdict": None,
    }
    if settings["approval_label"] in labels:
        pr["approval_labelled_at"] = label_time(repo, raw["number"], settings["approval_label"])
        if repo in settings["propr_repositories"]:
            pr["propr_verdict"] = propr_verdict(repo, raw["number"], token)
    return pr


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["denetim"]:
        audit_parser = argparse.ArgumentParser(prog="pr_karar.py denetim", description="K-07 ve K-08 kurallarını commit listesinde denetler.")
        audit_parser.add_argument("--commits", required=True, help="GitHub REST commit listesi (JSON dosyası)")
        audit_parser.add_argument("--mode", help="rapor ya da durdur. Verilmezse kurallar.json değeri kullanılır.")
        audit_args = audit_parser.parse_args(argv[1:])
        return audit(audit_args.commits, audit_args.mode)
    parser = argparse.ArgumentParser(description="Açık PR'lar için tek karar verir.")
    parser.add_argument("repo", help="owner/repo")
    parser.add_argument("--pr", type=int, help="yalnız bu PR")
    parser.add_argument("--json", action="store_true", help="çıktıyı JSON yaz")
    args = parser.parse_args(argv)
    settings = load_settings()
    token = gh_token()
    fields = "number,title,headRefOid,isDraft,mergeable,mergeStateStatus,labels,statusCheckRollup,files"
    if args.pr:
        raws = [gh("pr", "view", str(args.pr), "-R", args.repo, "--json", fields)]
    else:
        raws = gh("pr", "list", "-R", args.repo, "--state", "open", "-L", "300", "--json", fields)
    # GitHub computes mergeability lazily. Ask again before treating the state as unknown.
    for attempt in range(2):
        unknown = [r for r in raws if r["mergeStateStatus"] == "UNKNOWN" or r["mergeable"] == "UNKNOWN"]
        if not unknown:
            break
        time.sleep(4)
        fresh = {r["number"]: gh("pr", "view", str(r["number"]), "-R", args.repo, "--json", fields) for r in unknown}
        raws = [fresh.get(r["number"], r) for r in raws]
    red = main_is_red(args.repo)
    green_tree = last_green_main_tree(args.repo) if red else None
    results = []
    for raw in sorted(raws, key=lambda r: r["number"]):
        pr = normalize(args.repo, raw, settings, token)
        result = decide(pr, settings, main_ci_red=red)
        if result["rule"] == "K-16" and restores_green_main(args.repo, pr["head"], green_tree):
            pr["restores_green_main"] = True
            result = decide(pr, settings, main_ci_red=red)
        result.update({"repo": args.repo, "number": pr["number"], "title": pr["title"][:70]})
        results.append(result)
    if args.json:
        json.dump(results, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0
    counts = collections.Counter(r["rule"] for r in results)
    for r in results:
        print("#%s %s | %s | İşi yapan: %s" % (r["number"], r["rule"], r["action"], r["owner"]))
        for key in ("command", "checks", "paths", "commit", "line", "limit", "propr_verdict"):
            if r.get(key):
                print("    %s: %s" % (key, r[key] if isinstance(r[key], str) else ", ".join(map(str, r[key]))))
    print("Toplam %d PR. Kurallara dağılım: %s" % (len(results), ", ".join("%s=%d" % kv for kv in sorted(counts.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
