#!/usr/bin/env python3
"""Generate PR author records or freeze an eligible transition list."""
import argparse
import functools
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

# Python's isolated mode does not add the script directory to sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from pr_karar import SHA, gh, load_settings  # noqa: E402

REPO = re.compile(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+")
ISSUE = re.compile(r"(?<![a-zA-Z0-9])AJA-[1-9][0-9]*(?![a-zA-Z0-9])")
CLAIM = re.compile(r"PR-YAZAR (\S+) ([0-9a-f]{40})")


def read_issue(read, identifier, company):
    issue = read(f"issues/{identifier}")
    if (not issue or issue["identifier"] != identifier or issue["companyId"] != company
            or not re.fullmatch(r"[a-zA-Z0-9-]+", issue["id"])):
        return None, []
    comments = read(f"issues/{issue['id']}/comments")
    if not isinstance(comments, list):
        return None, []
    return issue, comments


def claims(comments, issue, company, key, head):
    for item in comments:
        if (item.get("companyId") != company or item.get("issueId") != issue
                or item.get("authorType") != "agent" or not item.get("authorAgentId")
                or item.get("authorUserId") or item.get("onBehalfOfUserId")
                or item.get("deletedAt") or not item.get("createdAt")
                or item["createdAt"] != item.get("updatedAt")):
            continue
        match = CLAIM.fullmatch(item.get("body", "").strip())
        if match and match.groups() == (key, head):
            yield item["authorAgentId"]


def no_committer_work(read, linked, committers):
    if not committers:
        return False
    for issue, comments in linked:
        runs = read(f"issues/{issue['id']}/runs")
        activity = read(f"issues/{issue['id']}/activity")
        if not isinstance(runs, list) or not isinstance(activity, list):
            return False
        if any(not run["agentId"] or run["agentId"] in committers for run in runs):
            return False
        if any(event["companyId"] != issue["companyId"]
               or event.get("agentId") in committers
               or (event["actorType"] == "agent" and event["actorId"] in committers)
               for event in activity):
            return False
        if (issue["assigneeAgentId"] in committers
                or any(item.get("authorAgentId") in committers for item in comments)):
            return False
    return True


def build_records(pulls, existing, company, committers, read, *, freeze=True):
    registry = {"ci_inputs": existing["ci_inputs"]} if "ci_inputs" in existing else {}
    transition = {}
    for repo, pr in pulls:
        head = pr["head"]["sha"]
        if not SHA.fullmatch(head):
            continue
        key = f"{repo}#{pr['number']}"
        identifiers = set(ISSUE.findall(pr.get("body") or ""))
        identifiers.update(ISSUE.findall(pr["head"]["ref"]))
        linked = [read_issue(read, identifier, company) for identifier in sorted(identifiers)]
        if not linked or any(issue is None for issue, _ in linked):
            continue

        authors = {
            (agent, issue["id"])
            for issue, comments in linked
            for agent in claims(comments, issue["id"], company, key, head)
        }
        if len(authors) != 1:
            continue
        author, issue_id = authors.pop()
        if not any(issue["id"] == issue_id and issue["assigneeAgentId"] == author
                   for issue, _ in linked):
            continue
        registry[key] = {"issue_id": issue_id, "author_agent_id": author, "head": head}
        if freeze and author not in committers and no_committer_work(read, linked, committers):
            transition[key] = head
    return registry, transition


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def paperclip_reader(api, key):
    if urllib.parse.urlsplit(api).scheme not in {"http", "https"}:
        raise ValueError("Paperclip adresi HTTP veya HTTPS olmalı.")
    opener = urllib.request.build_opener(NoRedirect())

    @functools.lru_cache(maxsize=None)
    def read(path):
        request = urllib.request.Request(
            f"{api.rstrip('/')}/api/{path}",
            headers={"Authorization": f"Bearer {key}"},
            method="GET",
        )
        try:
            with opener.open(request, timeout=10) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise

    return read


def open_pulls(repos):
    for repo in sorted(set(repos)):
        pages = gh("api", f"repos/{repo}/pulls?state=open&per_page=100", "--paginate", "--slurp")
        for page in pages:
            for pr in page:
                if pr["state"] == "open":
                    yield repo, pr


def write_json(path, data, *, once=False):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False,
    ) as temporary:
        staged = Path(temporary.name)
        try:
            json.dump(data, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
            temporary.close()
            if once:
                os.link(staged, path)
            else:
                staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="PR yazar kaydını veya geçiş listesini üretir.")
    parser.add_argument("repos", nargs="+", metavar="SAHIP/DEPO")
    parser.add_argument("--registry", required=True, type=Path, help="RTE kayıt dosyasının yolu")
    parser.add_argument("--transition", type=Path, help="Bir kez yazılacak geçiş listesinin yolu")
    args = parser.parse_args()
    if any(not REPO.fullmatch(repo) for repo in args.repos):
        parser.error("Depoları sahip/depo biçiminde yazın.")
    if args.transition and args.transition.exists():
        parser.error("Geçiş listesi zaten var.")
    try:
        api = os.environ["PAPERCLIP_API_URL"]
        key = os.environ["PAPERCLIP_READ_ONLY_API_KEY"]
        company = os.environ["PAPERCLIP_COMPANY_ID"]
        if not all((api, key, company)):
            raise ValueError("Paperclip bağlantı bilgisi eksik.")
        read = paperclip_reader(api, key)
        with args.registry.open(encoding="utf-8") as source:
            existing = json.load(source)
        if not isinstance(existing, dict):
            raise ValueError("RTE kayıt dosyasının biçimi geçersiz.")
        committers = {agent for team in load_settings()["committer_teams"].values() for agent in team}
        registry, transition = build_records(
            open_pulls(args.repos), existing, company, committers, read,
            freeze=args.transition is not None,
        )
        if args.transition:
            write_json(args.transition, transition, once=True)
        else:
            write_json(args.registry, registry)
    except (KeyError, OSError, ValueError, TypeError, AttributeError):
        parser.exit(1, "Kayıt yazılamadı. Dosyaları ve salt okunur erişimi kontrol edin.\n")


if __name__ == "__main__":
    main()
