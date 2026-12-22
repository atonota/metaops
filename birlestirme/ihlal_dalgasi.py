#!/usr/bin/env python3
"""Measure K-07 and K-08 violations on open PRs and build five-PR fix waves.

All commit message and identity checks delegate directly to pr_karar.py so no
rule is ever written twice. Unlike `pr_karar.py <repo>`, which stops at the
first matching rule (such as K-02, K-03 or K-05), this tool inspects the commit
list of every open pull request and groups violating PRs into waves of at most
five pull requests.

Usage:
  ihlal_dalgasi.py [SAHIP/DEPO ...] [--dalga-boyu N] [--kayit DOSYA] [--json]
Needs the gh CLI. Read-only: never modifies any repository or pull request.
"""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pr_karar  # noqa: E402

MAX_DALGA_BOYU = 5
DEFAULT_REPOS = (
    "atonota/corecore",
    "atonota/corecore-web",
    "atonota/metaops",
    "atonota/safeboard",
)
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ISSUE_PATTERN = re.compile(r"(?<![A-Za-z0-9])AJA-[1-9][0-9]*(?![A-Za-z0-9])", re.I)


def gh_call(*args):
    return pr_karar.gh(*args)


def flatten_pages(pages):
    items = []
    for page in pages or ():
        if isinstance(page, list):
            items.extend(page)
        elif page is not None:
            items.append(page)
    return items


def extract_issues(*texts):
    found = {
        match.upper()
        for text in texts
        if isinstance(text, str)
        for match in ISSUE_PATTERN.findall(text)
    }
    return sorted(found, key=lambda item: int(item.split("-", 1)[1]))


def pr_yazari_bul(repo, pr, registry):
    """Find the recorded author agent, GitHub login, and linked AJA task IDs."""
    yazar_ajan = None
    kayit_isi = None
    if isinstance(registry, dict):
        try:
            entry = pr_karar.registry_entry(registry, repo, f"#{pr['number']}")
            if isinstance(entry, dict):
                agent = entry.get("author_agent_id")
                issue = entry.get("issue_id")
                if isinstance(agent, str) and agent.strip():
                    yazar_ajan = agent.strip()
                if isinstance(issue, str) and issue.strip():
                    kayit_isi = issue.strip()
        except (KeyError, TypeError):
            pass
    github_yazari = (
        ((pr.get("user") or {}).get("login"))
        or ((pr.get("author") or {}).get("login"))
        or None
    )
    head_ref = ((pr.get("head") or {}).get("ref")) or pr.get("headRefName") or ""
    isler = extract_issues(head_ref, pr.get("title") or "", pr.get("body") or "")
    return {
        "yazar_ajan": yazar_ajan,
        "kayit_isi": kayit_isi,
        "github_yazari": github_yazari,
        "isler": isler,
    }


def dalgalara_bol(ihlalli_prlar, dalga_boyu=MAX_DALGA_BOYU):
    """Split violating PRs deterministically into waves of at most five PRs."""
    if type(dalga_boyu) is not int or dalga_boyu < 1 or dalga_boyu > MAX_DALGA_BOYU:
        raise ValueError(f"Dalga boyu 1 ile {MAX_DALGA_BOYU} arasında tam sayı olmalı.")
    sirali = sorted(ihlalli_prlar, key=lambda item: (item["repo"], item["number"]))
    dalgalar = []
    for index in range(0, len(sirali), dalga_boyu):
        parca = sirali[index:index + dalga_boyu]
        dalgalar.append({
            "dalga": len(dalgalar) + 1,
            "pr_sayisi": len(parca),
            "prlar": parca,
        })
    return dalgalar


def load_registry(path=None):
    if path is not None:
        with Path(path).open(encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("Yazar kayıt dosyası JSON nesnesi olmalı.")
        return data
    try:
        data = pr_karar.trusted_registry()
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def measure_repositories(repos, *, settings=None, registry=None, dalga_boyu=MAX_DALGA_BOYU, gh_fn=None):
    """Scan open PRs of `repos` using pr_karar.commit_violations and group into waves."""
    dalgalara_bol([], dalga_boyu=dalga_boyu)
    unique_repos = list(dict.fromkeys(repos))
    if not unique_repos or any(not isinstance(r, str) or not REPO_PATTERN.fullmatch(r) for r in unique_repos):
        raise ValueError("Depo adları sahip/depo biçiminde olmalı.")
    if settings is None:
        settings = pr_karar.load_settings()
    if registry is None:
        registry = load_registry()
    caller = gh_call if gh_fn is None else gh_fn

    depolar = []
    ihlalli_prlar = []
    toplam_acik = 0

    for repo in unique_repos:
        pull_pages = caller("api", f"repos/{repo}/pulls?state=open&per_page=100", "--paginate", "--slurp")
        pulls = [
            pr for pr in flatten_pages(pull_pages)
            if isinstance(pr, dict) and (pr.get("state") or "open") == "open"
        ]
        pulls.sort(key=lambda pr: pr["number"])
        toplam_acik += len(pulls)
        depo_ihlalli_pr = 0
        depo_ihlal_sayisi = 0

        for pr in pulls:
            commit_pages = caller("api", f"repos/{repo}/pulls/{pr['number']}/commits", "--paginate", "--slurp")
            raw_commits = flatten_pages(commit_pages)
            commits = [pr_karar.commit_from_api(c) for c in raw_commits]
            violations = pr_karar.commit_violations(commits, settings)
            if not violations:
                continue
            depo_ihlalli_pr += 1
            depo_ihlal_sayisi += len(violations)
            yazar = pr_yazari_bul(repo, pr, registry)
            ihlalli_prlar.append({
                "repo": repo,
                "number": pr["number"],
                "title": pr.get("title") or "",
                "branch": ((pr.get("head") or {}).get("ref")) or "",
                "head": ((pr.get("head") or {}).get("sha")) or "",
                "is_draft": bool(pr.get("draft")),
                "github_yazari": yazar["github_yazari"],
                "yazar_ajan": yazar["yazar_ajan"],
                "isler": yazar["isler"],
                "kurallar": sorted({v["rule"] for v in violations}),
                "ihlal_sayisi": len(violations),
                "ihlaller": violations,
            })

        depolar.append({
            "repo": repo,
            "acik_pr_sayisi": len(pulls),
            "ihlalli_pr_sayisi": depo_ihlalli_pr,
            "ihlal_sayisi": depo_ihlal_sayisi,
        })

    sirali_ihlalli = sorted(ihlalli_prlar, key=lambda item: (item["repo"], item["number"]))
    dalgalar = dalgalara_bol(sirali_ihlalli, dalga_boyu=dalga_boyu)
    return {
        "dalga_boyu": dalga_boyu,
        "toplam_acik_pr": toplam_acik,
        "ihlalli_pr_sayisi": len(sirali_ihlalli),
        "toplam_ihlal_sayisi": sum(item["ihlal_sayisi"] for item in sirali_ihlalli),
        "depolar": depolar,
        "ihlalli_prlar": sirali_ihlalli,
        "dalgalar": dalgalar,
    }


def print_report(result, as_json=False):
    if as_json:
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return 0

    for depo in result["depolar"]:
        print(
            f"{depo['repo']}: {depo['acik_pr_sayisi']} açık PR, "
            f"{depo['ihlalli_pr_sayisi']} ihlalli PR ({depo['ihlal_sayisi']} ihlal)"
        )
    print(
        f"Toplam açık PR: {result['toplam_acik_pr']}. "
        f"Açık PR'larda ihlalli PR sayısı: {result['ihlalli_pr_sayisi']} "
        f"(toplam {result['toplam_ihlal_sayisi']} commit ihlali)."
    )
    if not result["dalgalar"]:
        print("Açık PR'larda ihlal yok.")
        return 0

    for wave in result["dalgalar"]:
        print(f"\n{wave['dalga']}. dalga ({wave['pr_sayisi']} PR):")
        for item in wave["prlar"]:
            yazar = item["yazar_ajan"] or "kayıt yok"
            github_yazari = item["github_yazari"] or "bilinmiyor"
            isler = ", ".join(item["isler"]) if item["isler"] else "yok"
            kurallar = ", ".join(item["kurallar"])
            print(
                f"  - {item['repo']}#{item['number']} ({item['branch']}) | "
                f"iş={isler} | yazar={yazar} | github={github_yazari} | "
                f"kurallar={kurallar} | ihlal={item['ihlal_sayisi']}"
            )
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ihlal_dalgasi.py",
        description="Açık PR'lardaki K-07 ve K-08 ihlallerini ölçer ve beşerli dalgalara böler.",
    )
    parser.add_argument(
        "repos",
        nargs="*",
        metavar="SAHIP/DEPO",
        help="Denetlenecek depolar. Verilmezse dört ana depo taranır.",
    )
    parser.add_argument(
        "--dalga-boyu",
        type=int,
        default=MAX_DALGA_BOYU,
        help=f"Her dalgadaki en çok PR sayısı (1..{MAX_DALGA_BOYU}, varsayılan {MAX_DALGA_BOYU}).",
    )
    parser.add_argument(
        "--kayit",
        help="Yazar kayıt JSON dosyasının yolu.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Çıktıyı JSON olarak yazar.",
    )
    args = parser.parse_args(argv)
    repos = args.repos or list(DEFAULT_REPOS)
    if any(not REPO_PATTERN.fullmatch(r) for r in repos):
        parser.error("Depo adları sahip/depo biçiminde olmalı.")
    if args.dalga_boyu < 1 or args.dalga_boyu > MAX_DALGA_BOYU:
        parser.error(f"--dalga-boyu 1 ile {MAX_DALGA_BOYU} arasında olmalı.")
    try:
        registry = load_registry(args.kayit)
    except (OSError, ValueError) as exc:
        parser.error(f"Yazar kayıt dosyası okunamadı: {exc}")
    result = measure_repositories(
        repos,
        registry=registry,
        dalga_boyu=args.dalga_boyu,
    )
    return print_report(result, as_json=args.json)


if __name__ == "__main__":
    sys.exit(main())
