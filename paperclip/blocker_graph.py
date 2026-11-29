#!/usr/bin/env python3
"""Rank open Paperclip blockers using the read-only company issue index."""
import argparse
from collections import defaultdict
import json
import os
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


CLOSED = {"done", "cancelled"}


def rank_blockers(issues):
    """Count distinct open issues downstream of each open blocker."""
    identifiers = {
        issue["id"]: issue["identifier"]
        for issue in issues
        if issue["status"] not in CLOSED
    }
    dependents = defaultdict(set)
    for issue in issues:
        if issue["id"] in identifiers:
            for blocker in issue["blockedBy"]:
                if blocker["id"] in identifiers:
                    dependents[blocker["id"]].add(issue["id"])

    ranking = []
    for blocker, direct in dependents.items():
        visited = {blocker}
        pending = list(direct)
        while pending:
            current = pending.pop()
            if current not in visited:
                visited.add(current)
                pending.extend(dependents.get(current, ()))
        if len(visited) > 1:
            ranking.append((identifiers[blocker], len(visited) - 1))
    return sorted(ranking, key=lambda row: (-row[1], row[0]))[:10]


def read_issues(api_url, company_id, token):
    endpoint = f"{api_url.rstrip('/')}/api/companies/{quote(company_id, safe='')}/issues"
    query = {
        "view": "index",
        "includeBlockedBy": "true",
        "sortField": "id",
        "sortDir": "asc",
        "limit": 100,
    }
    issues = []
    while True:
        request = Request(f"{endpoint}?{urlencode(query)}", method="GET")
        if token:
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        with urlopen(request, timeout=30) as response:
            rows = json.load(response)
            if not isinstance(rows, list) or any(
                not isinstance(row.get("blockedBy"), list) for row in rows
            ):
                raise ValueError("İş listesinde engel bağlantıları eksik.")
            issues.extend(rows)
            has_more = response.headers.get("X-Paperclip-Has-More")
            if has_more == "false":
                return issues
            cursor = response.headers.get("X-Paperclip-Next-After-Id")
            if has_more != "true" or not cursor or cursor <= query.get("afterId", ""):
                raise ValueError("API, iş listesinin tamamını okumaya izin vermedi.")
            query["afterId"] = cursor


def main():
    parser = argparse.ArgumentParser(description="En çok işi bekleten 10 engeli gösterir.")
    parser.add_argument("--url", default=os.environ.get("PAPERCLIP_API_URL"))
    parser.add_argument("--company", default=os.environ.get("PAPERCLIP_COMPANY_ID"))
    args = parser.parse_args()
    if not args.url or not args.company:
        parser.error("Paperclip adresini ve şirket kimliğini girin.")
    url = urlsplit(args.url)
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        parser.error("Uzak Paperclip adresi HTTPS kullanmalı.")
    try:
        rows = read_issues(args.url, args.company, os.environ.get("PAPERCLIP_API_KEY"))
        ranking = rank_blockers(rows)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"Rapor hazırlanamadı. {error}\n")
    if not ranking:
        print("Açık işleri bekleten engel bulunamadı.")
    for identifier, count in ranking:
        print(f"{identifier}  {count}")


if __name__ == "__main__":
    main()
