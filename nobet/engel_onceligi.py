#!/usr/bin/env python3
"""Blocker priority tool (AJA-6806). Owner rule (AJA-6804): an issue that holds
up another issue comes first.

Rule 1: a root blocker gets at least the highest priority of the issues that
wait for it and at least "high". A root that holds up `kritik_esik` or more
issues becomes "critical". A priority is never lowered.

Rule 2: a "blocked" issue whose blockers are all "done" or "cancelled" becomes
"todo". Paperclip does not count a "cancelled" blocker as finished, so that
link is removed first and the status changes with a second request. An issue
with a pending question or approval card is left alone.

Measurements (AJA-7099): a stale issue whose execution run is queued, running
or waits for a retry already has a wake, so it is not stuck and is not opened.
The tool also counts "blocked" issues with no blocker link and names them.
From `yazilmamis_esik` such issues on, it prints a "DİKKAT" line.

A root blocker is an open issue that waits for no open issue but holds up a
"blocked" issue, directly or through a chain. The method comes from
~/.config/claude-denetim/engel/engel_olc.py (kok_sirasi).

Safety:
  - Without --uygula the tool only reports. It sends no write request.
  - At most `acma_tavani` issues become "todo" in one run (348 issues opened
    at once on 29 November 2026 and Paperclip went down).
  - Every change is appended to engel-onceligi-kayit.jsonl in NOBET_DURUM_DIR
    with the issue, the old value and the new value.
  - A change that is already in that record is not sent again.
  - No change is sent while the 1-minute load is at or above NOBET_YUK_SINIR.
    The load is sampled again before every change.
  - The tool sets up no schedule. The RTE duty calls it.

Settings: nobet/engel_onceligi_ayar.json, or the file named by ENGEL_ONCELIGI_AYAR.
Exit code: 0 when all is fine, 1 on an error or a "DİKKAT" line.
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paperclip_baglanti as pc  # noqa: E402

RANKS = {"low": 0, "medium": 1, "high": 2, "critical": 3}
NAMES = {rank: name for name, rank in RANKS.items()}
CLOSED = ("done", "cancelled")
WAITING_APPROVAL = ("pending", "revision_requested")
PAGE_SIZE = 200
RECORD_NAME = "engel-onceligi-kayit.jsonl"
DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engel_onceligi_ayar.json")
ID_RE = re.compile(r"[a-zA-Z0-9_-]+")
OPEN_PAUSE = 2
OPEN_NOTE = ("İş sahibi: işe kaldığınız yerden devam edin. "
             "İşin bütün engelleri bitti. Engel önceliği aracı işi todo yaptı. "
             "Kural AJA-6804 ve AJA-7099 işlerindedir.")
WAKE_STATES = ("queued", "running", "scheduled_retry")
UNWRITTEN_LIMIT = 5
NAME_LIMIT = 30


def valid_id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


# ---------- pure functions ----------

def read_config(path):
    """Return (kritik_esik, acma_tavani). Raise ValueError on a broken file."""
    try:
        with open(path, encoding="utf-8") as handle:
            values = json.load(handle)
    except (OSError, ValueError) as err:
        raise ValueError(f"ayar dosyası okunamadı ({path}): {err}")
    result = []
    for key in ("kritik_esik", "acma_tavani"):
        value = values.get(key) if isinstance(values, dict) else None
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"ayar dosyasında {key} 1 ya da daha büyük bir tam sayı olmalıdır ({path})")
        result.append(value)
    return tuple(result)


def is_open(issue_id, info):
    return issue_id in info and info[issue_id].get("status") not in CLOSED


def root_blockers(links, info):
    """Return {root id: set of blocked issue ids that wait for it}."""
    def open_blockers(issue_id):
        return [b for b in links.get(issue_id, []) if is_open(b, info)]

    waiting = {}
    for start in links:
        seen, stack, roots = set(), list(open_blockers(start)), set()
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            ahead = open_blockers(node)
            if ahead:
                stack.extend(ahead)
            else:
                roots.add(node)
        if not roots and seen:
            roots = seen  # a pure cycle: every issue in it counts as a root
        for root in roots:
            waiting.setdefault(root, set()).add(start)
    return waiting


def target_priority(current, waiting_priorities, waiting_count, critical_at):
    """The priority rule 1 asks for. Never below the current one. None when unknown."""
    if current not in RANKS:
        return None
    rank = max([RANKS["high"]] + [RANKS[p] for p in waiting_priorities if p in RANKS])
    if waiting_count >= critical_at:
        rank = RANKS["critical"]
    return NAMES[max(rank, RANKS[current])]


def stale_issues(links, info, half_done=()):
    """Blocked issues whose blockers are all closed. An issue without a blocker
    link may wait for something outside Paperclip, so it is not stale, unless
    this tool removed its links in an earlier run and could not finish."""
    result = []
    for issue_id, blockers in links.items():
        if not all(info.get(b, {}).get("status") in CLOSED for b in blockers):
            continue
        if blockers or issue_id in half_done:
            result.append(issue_id)
    return result


def unwritten_issues(links, half_done=()):
    """Blocked issues with no blocker link. An issue whose links this tool removed
    is not counted: the tool opens it in the next run."""
    return [i for i, blockers in links.items() if not blockers and i not in half_done]


def has_wake(issue):
    """True when the issue's execution run is queued, running or waits for a retry.
    Raise RuntimeError when the run cannot be read."""
    run_id = issue.get("executionRunId")
    if not run_id:
        return False
    if not valid_id(run_id):
        raise RuntimeError("çalışma kimliği doğrulanamadı")
    status, run = pc.get(f"/heartbeat-runs/{run_id}")
    if status != 200 or not isinstance(run, dict) or run.get("id") != run_id:
        raise RuntimeError(f"çalışma okunamadı (HTTP {status})")
    return run.get("issueId") == issue.get("id") and run.get("status") in WAKE_STATES


def open_order(issue_id, info):
    row = info[issue_id]
    number = re.search(r"(\d+)$", str(row.get("identifier") or ""))
    return (-RANKS.get(row.get("priority"), -1), int(number.group(1)) if number else 0, issue_id)


def record_keys(records):
    """Return (set of change keys, ids whose links were removed but that were not opened)."""
    keys, half_done = set(), set()
    for row in records:
        issue_id, field = row.get("id"), row.get("alan")
        if field == "priority":
            keys.add((issue_id, field, row.get("eski"), row.get("yeni")))
        elif field == "blockedByIssueIds":
            keys.add((issue_id, field, tuple(row.get("eski") or ()), tuple(row.get("yeni") or ())))
            half_done.add(issue_id)
        elif field == "status":
            keys.add((issue_id, field, tuple(row.get("engeller") or ())))
            half_done.discard(issue_id)
    return keys, half_done


# ---------- Paperclip reads ----------

def read_blocked(company):
    """Return (links, info) for every blocked issue of the company and its blockers."""
    links, info = {}, {}
    blockers = {}
    after_id = ""
    page_path = f"/companies/{company}/issues?status=blocked&limit={PAGE_SIZE}&sortField=id&sortDir=asc"
    while True:
        status, rows = pc.get(f"{page_path}&afterId={after_id}" if after_id else page_path)
        if status != 200 or not isinstance(rows, list):
            raise RuntimeError(f"Paperclip iş listesi okunamadı (HTTP {status}).")
        if not rows:
            break
        for row in rows:
            issue_id = row.get("id") if isinstance(row, dict) else None
            if not valid_id(issue_id) or issue_id <= after_id or row.get("companyId") != company:
                raise RuntimeError("Paperclip iş listesi doğrulanamadı.")
            after_id = issue_id
            if row.get("status") != "blocked":
                continue
            status, detail = pc.get(f"/issues/{issue_id}")
            if status != 200 or not isinstance(detail, dict) or detail.get("id") != issue_id:
                raise RuntimeError(f"{row.get('identifier')} işi okunamadı (HTTP {status}).")
            if detail.get("status") != "blocked":
                continue  # the issue changed while the list was read
            blocked_by = detail.get("blockedBy") or []
            if not all(isinstance(b, dict) and valid_id(b.get("id")) for b in blocked_by):
                raise RuntimeError(f"{row.get('identifier')} işinin engel listesi doğrulanamadı.")
            info[issue_id] = detail
            links[issue_id] = [b["id"] for b in blocked_by]
            for blocker in blocked_by:
                blockers.setdefault(blocker["id"], blocker)
    for blocker_id, blocker in blockers.items():
        info.setdefault(blocker_id, blocker)
    return links, info


def waiting_card(issue_id):
    """Return a short reason when a card waits for an answer, "" when none does.
    Raise RuntimeError when the cards cannot be read."""
    status, cards = pc.get(f"/issues/{issue_id}/interactions")
    if status != 200 or not isinstance(cards, list):
        raise RuntimeError(f"kart listesi okunamadı (HTTP {status})")
    if any(isinstance(c, dict) and c.get("status") == "pending" for c in cards):
        return "yanıt bekleyen kart var"
    status, approvals = pc.get(f"/issues/{issue_id}/approvals")
    if status != 200 or not isinstance(approvals, list):
        raise RuntimeError(f"onay listesi okunamadı (HTTP {status})")
    if any(isinstance(a, dict) and a.get("status") in WAITING_APPROVAL for a in approvals):
        return "yanıt bekleyen onay kartı var"
    return ""


# ---------- record file ----------

def record_path():
    return os.path.join(pc.durum_dir(), RECORD_NAME)


def read_records():
    try:
        with open(record_path(), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    except FileNotFoundError:
        return []


def write_record(issue, field, old, new, **extra):
    row = {"zaman": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "is": issue.get("identifier"), "id": issue["id"],
           "alan": field, "eski": old, "yeni": new}
    row.update(extra)
    with open(record_path(), "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------- the two rules ----------

class Run:
    def __init__(self, apply, load, sleep):
        self.apply = apply
        self.load = load
        self.sleep = sleep
        self.problems = 0
        self.keys, self.half_done = record_keys(read_records())

    def warn(self, text):
        self.problems += 1
        print("DİKKAT: " + text)

    def error(self, text):
        self.problems += 1
        print("HATA: " + text)

    def load_allows_write(self):
        """Sample the load again: reading the blocked issues takes a while."""
        return pc.wait_for_load(load=self.load, sleep=self.sleep, tries=1)

    def send(self, issue, body):
        status, reply = pc.patch(f"/issues/{issue['id']}", body)
        if 200 <= status < 300:
            return True
        self.error(f"{issue.get('identifier')} değişmedi (HTTP {status}). {str(reply.get('error'))[:120]}")
        return False

    def raise_roots(self, links, info, critical_at):
        roots = root_blockers(links, info)
        low = sum(1 for r in roots if info[r].get("priority") in ("low", "medium"))
        print(f"Ölçüm 1: önceliği low ya da medium olan kök engel sayısı {low}.")
        for root in sorted(roots, key=lambda r: (-len(roots[r]), str(info[r].get("identifier")))):
            issue, waiting = info[root], roots[root]
            name, current = issue.get("identifier"), issue.get("priority")
            new = target_priority(current, [info[w].get("priority") for w in waiting], len(waiting), critical_at)
            if new is None:
                self.warn(f"{name} işinin önceliği tanınmadı ({current}). Araç bu işe dokunmadı.")
                continue
            if new == current:
                continue
            what = f"{name} {len(waiting)} işi bekletiyor. Öncelik {current} değerinden {new} değerine çıkar."
            key = (root, "priority", current, new)
            if key in self.keys:
                self.warn(f"{name} önceliği daha önce {new} yapıldı. Paperclip yine {current} gösteriyor. "
                          "Araç değişikliği yinelemedi.")
            elif not self.apply:
                print("Öneri: " + what)
                issue["priority"] = new  # rule 2 orders the issues by the new priority
            elif not self.load_allows_write():
                self.warn("Yük yüksek. Araç kalan kök engellerin önceliğini değiştirmedi.")
                break
            elif self.send(issue, {"priority": new}):
                write_record(issue, "priority", current, new)
                self.keys.add(key)
                issue["priority"] = new
                pc.log("Kök engel önceliği yükseldi. " + what)

    def count_unwritten(self, links, info):
        names = sorted((str(info[i].get("identifier")) for i in unwritten_issues(links, self.half_done)),
                       key=lambda n: (len(n), n))
        print(f"Ölçüm 4: engeli yazılmamış blocked iş sayısı {len(names)}.")
        if names:
            more = f" ve {len(names) - NAME_LIMIT} iş daha" if len(names) > NAME_LIMIT else ""
            print(f"Engeli yazılmamış işler: {', '.join(names[:NAME_LIMIT])}{more}.")
        if len(names) >= UNWRITTEN_LIMIT:
            self.warn(f"{len(names)} blocked işin engeli yazılmamış. İşin sahibi beklediği işi "
                      "engel alanına yazar ya da işi sürdürür.")

    def open_stale(self, links, info, limit):
        stale = sorted(stale_issues(links, info, self.half_done), key=lambda i: open_order(i, info))
        print(f"Ölçüm 2: engelleri bitmiş ama blocked duran iş sayısı {len(stale)}.")
        stuck, queued, unknown = [], 0, {}
        for issue_id in stale:
            try:
                if has_wake(info[issue_id]):
                    queued += 1
                    continue
            except RuntimeError as err:
                unknown[issue_id] = str(err)
            stuck.append(issue_id)
        print(f"Ölçüm 3: bunlardan kuyrukta çalışması olan iş {queued}, takılı iş {len(stuck)}.")
        opened = 0
        for issue_id in stuck:
            issue, name = info[issue_id], info[issue_id].get("identifier")
            if issue_id in unknown:
                self.warn(f"{name} işinin çalışması denetlenemedi: {unknown[issue_id]}. Araç işi açmadı.")
                continue
            try:
                reason = waiting_card(issue_id)
            except RuntimeError as err:
                self.warn(f"{name} işinin kartları denetlenemedi: {err}. Araç işi açmadı.")
                continue
            if reason:
                print(f"{name} açılmadı: {reason}.")
                continue
            blockers = links[issue_id]
            kept = [b for b in blockers if info[b].get("status") != "cancelled"]
            link_key = (issue_id, "blockedByIssueIds", tuple(blockers), tuple(kept))
            status_key = (issue_id, "status", tuple(sorted(blockers)))
            if status_key in self.keys or (kept != blockers and link_key in self.keys):
                self.warn(f"{name} daha önce açıldı. Paperclip işi yine blocked gösteriyor. "
                          "Araç değişikliği yinelemedi. İşin sahibi eski engel bağını kaldırır.")
                continue
            if opened >= limit:
                print(f"Tavan {limit} işe ulaştı. Araç kalan işlere sonraki çalışmada bakar.")
                break
            if not self.apply:
                extra = f" Önce {len(blockers) - len(kept)} iptal edilmiş engel bağı kalkar." if kept != blockers else ""
                print(f"Öneri: {name} todo olur.{extra}")
                opened += 1
                continue
            if not self.load_allows_write():
                self.warn("Yük yüksek. Araç kalan işleri açmadı.")
                break
            if kept != blockers:
                if not self.send(issue, {"blockedByIssueIds": kept}):
                    continue
                write_record(issue, "blockedByIssueIds", blockers, kept)
                self.keys.add(link_key)
                pc.log(f"İptal edilmiş engel bağı kalktı: {name}.")
                if not self.load_allows_write():
                    self.warn(f"Yük yüksek. {name} işinin bağı kalktı ama iş açılmadı. "
                              "Araç işi sonraki çalışmada açar.")
                    break
            if not self.send(issue, {"status": "todo", "comment": OPEN_NOTE}):
                continue
            write_record(issue, "status", "blocked", "todo", engeller=sorted(blockers))
            self.keys.add(status_key)
            pc.log(f"Engeli bitmiş iş açıldı: {name} todo oldu.")
            opened += 1
            self.sleep(OPEN_PAUSE)


def main(argv=None, load=None, sleep=None):
    parser = argparse.ArgumentParser(description="Kök engelin önceliğini yükseltir. Engeli bitmiş işi açar.")
    parser.add_argument("--uygula", action="store_true",
                        help="Değişiklikleri Paperclip'e gönderir. Bu seçenek yoksa araç yalnız rapor yazar.")
    args = parser.parse_args(argv)
    sleep = sleep or time.sleep
    try:
        critical_at, open_limit = read_config(os.environ.get("ENGEL_ONCELIGI_AYAR") or DEFAULT_CONFIG)
    except ValueError as err:
        print(f"HATA: {err}")
        return 1
    company = os.environ.get("PAPERCLIP_COMPANY_ID") or ""
    if not valid_id(company):
        print("HATA: PAPERCLIP_COMPANY_ID yok. Araç çalışmadı.")
        return 1
    if not pc.wait_for_load(load=load, sleep=sleep, tries=8):
        print("Yük yüksek. Engel önceliği aracı çalışmadı.")
        return 1
    try:
        links, info = read_blocked(company)
        run = Run(args.uygula, load, sleep)
    except (RuntimeError, ValueError, OSError) as err:
        print(f"HATA: {err}")
        return 1
    print(f"Engelli iş sayısı {len(links)}.")
    run.raise_roots(links, info, critical_at)
    run.open_stale(links, info, open_limit)
    run.count_unwritten(links, info)
    if not args.uygula:
        print("Araç yalnız rapor yazdı. Değişiklik için --uygula seçeneğini verin.")
    return 1 if run.problems else 0


if __name__ == "__main__":
    sys.exit(main())
