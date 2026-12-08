#!/usr/bin/env python3
"""Return stuck `blocked` issues (no open blocker) back to `todo`.

Paperclip marks an issue `blocked` when an agent run dies (provider overloaded
and retries exhausted, or the model is rejected). The status arbiter binds a
`board`-owned unblock descriptor, not a blocker issue, so nothing ever wakes the
issue: it sits in `blocked` with no open blocker. This guard finds those issues
and returns the safe ones to `todo`. An issue with a real open blocker, or one
waiting on a review, is left untouched.

The default run only reports (the AJA-6979 metric). Pass --yaz to write.
Only the standard library is used.

Run: python3 -I paperclip/engelsiz_blocked.py --sirket <id> [--fark] [--yaz]
"""
import argparse
import json
import os
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen


CLOSED = {"done", "cancelled"}
AUDIT_COMMENT = (
    "AJA-6979 engelsiz_blocked koruması: bu işin açık engeli yok. "
    "Ölen run işi bağsız 'blocked' bıraktı. Durum 'todo' yapıldı."
)


class Stop(Exception):
    """A clean, expected stop with a Turkish message for the operator."""


def open_blockers(issue):
    """Blockers of this issue that are still open (not done or cancelled)."""
    return [
        blocker
        for blocker in issue.get("blockedBy") or []
        if blocker.get("status") not in CLOSED
    ]


def stuck_candidates(issues):
    """Issues that are `blocked` yet have no open blocker issue."""
    return [
        issue
        for issue in issues
        if issue.get("status") == "blocked" and not open_blockers(issue)
    ]


def reset_decision(detail):
    """Decide what to do with one blocked issue.

    Returns (action, reason). action is "ac" (return to todo), "beklet" (hold,
    a real blocker or a pending review) or "atla" (not blocked any more).
    The server's own `blockerAttention.unresolvedBlockerCount` wins when present;
    otherwise the open blocker list is the fallback.
    """
    if detail.get("status") != "blocked":
        return "atla", "artık blocked değil"
    attention = detail.get("blockerAttention") or {}
    unresolved = attention.get("unresolvedBlockerCount")
    if unresolved is None:
        unresolved = len(open_blockers(detail))
    if unresolved > 0:
        return "beklet", f"açık engel var ({unresolved})"
    review_state = (detail.get("reviewAttention") or {}).get("state")
    if review_state not in (None, "none"):
        return "beklet", f"inceleme bekliyor: {review_state}"
    return "ac", "açık engeli yok"


def _get(url, token, timeout=30):
    request = Request(url, method="GET")
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=timeout) as response:
        return json.load(response), response.headers


def read_issues(api_url, company_id, token):
    """Read the full company issue index with blocker links."""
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
        rows, headers = _get(f"{endpoint}?{urlencode(query)}", token)
        if not isinstance(rows, list):
            raise Stop("API iş listesini dizi olarak vermedi.")
        issues.extend(rows)
        if headers.get("X-Paperclip-Has-More") == "false":
            return issues
        cursor = headers.get("X-Paperclip-Next-After-Id")
        if headers.get("X-Paperclip-Has-More") != "true" or not cursor \
                or cursor <= query.get("afterId", ""):
            raise Stop("API, iş listesinin tamamını okumaya izin vermedi.")
        query["afterId"] = cursor


def read_detail(api_url, issue_id, token):
    detail, _ = _get(
        f"{api_url.rstrip('/')}/api/issues/{quote(issue_id, safe='')}", token
    )
    return detail


def reset_to_todo(api_url, issue_id, token, comment):
    body = json.dumps({"status": "todo", "comment": comment}).encode("utf-8")
    request = Request(
        f"{api_url.rstrip('/')}/api/issues/{quote(issue_id, safe='')}",
        data=body,
        method="PATCH",
    )
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        return response.status


def _require_local_or_https(parser, api_url):
    url = urlsplit(api_url)
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
    ):
        parser.error("Uzak Paperclip adresi HTTPS kullanmalı.")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Açık engeli olmayan 'blocked' işleri bulur ve güvenli olanları 'todo' yapar."
    )
    parser.add_argument("--url", default=os.environ.get("PAPERCLIP_API_URL", "http://127.0.0.1:3100"))
    parser.add_argument("--sirket", default=os.environ.get("PAPERCLIP_COMPANY_ID"))
    parser.add_argument("--fark", action="store_true", help="Her adayı ve kararını ayrı satırda göster.")
    parser.add_argument("--yaz", action="store_true", help="Güvenli adayları gerçekten 'todo' yap.")
    args = parser.parse_args(argv)
    if not args.sirket:
        parser.error("--sirket ya da PAPERCLIP_COMPANY_ID gerekli.")
    _require_local_or_https(parser, args.url)

    token = os.environ.get("PAPERCLIP_API_KEY")
    try:
        issues = read_issues(args.url, args.sirket, token)
    except (OSError, ValueError, Stop) as error:
        parser.exit(1, f"İş listesi okunamadı. {error}\n")

    candidates = stuck_candidates(issues)
    print("YAZMA KİPİ" if args.yaz else "DENEME KİPİ: hiçbir iş değişmez. Yazmak için --yaz verin.")
    print(f"Açık engeli olmayan 'blocked' iş sayısı: {len(candidates)}")

    acilan = 0
    bekleyen = 0
    for issue in candidates:
        identifier = issue.get("identifier", issue.get("id", "?"))
        try:
            if args.yaz:
                detail = read_detail(args.url, issue["id"], token)
                action, reason = reset_decision(detail)
            else:
                action, reason = reset_decision(issue)
        except (OSError, ValueError, Stop) as error:
            print(f"  {identifier}: okunamadı, atlandı ({error})")
            continue

        if action == "ac":
            acilan += 1
            if args.yaz:
                try:
                    status = reset_to_todo(args.url, issue["id"], token, AUDIT_COMMENT)
                    print(f"  {identifier}: todo yapıldı (HTTP {status})")
                except (OSError, ValueError) as error:
                    print(f"  {identifier}: yazılamadı ({error})")
            elif args.fark:
                print(f"  {identifier}: todo yapılacak — {reason}")
        else:
            bekleyen += 1
            if args.fark or args.yaz:
                print(f"  {identifier}: beklet — {reason}")

    print(f"Todo yapıl{'an' if args.yaz else 'acak'}: {acilan} | beklet: {bekleyen}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
