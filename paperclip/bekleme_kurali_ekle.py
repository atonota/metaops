#!/usr/bin/env python3
"""Add the "Bekleme kuralı" section to every Paperclip agent file (AJA-3479).

The rule text comes only from kurallar/bekleme-kurali.md next to this script.
Targets come only from the Paperclip agent list API. Dry run is the default;
pass --yaz to write. Only the standard library is used.

Run: python3 -I paperclip/bekleme_kurali_ekle.py [--fark] [--yaz]
"""
import argparse
import datetime
import difflib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from urllib.parse import quote
from urllib.request import Request, urlopen

RULE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kurallar", "bekleme-kurali.md")
DEVRI_HEADING = "## İş devri kuralı"
HERKES_HEADING = "## Herkes için kurallar"
OLD_LINE = (
    "3. Çalışmayı bitirmeden önce arka planda başlattığınız işleri "
    "durdurun ya da bitmesini bekleyin."
)
NEW_LINE = '3. Arka planda bekleyen işler için "Bekleme kuralı" bölümüne uyun.'
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class Stop(Exception):
    """A safety check failed. Nothing is written."""


def read_rule():
    with open(RULE_FILE, encoding="utf-8") as fh:
        lines = fh.read().rstrip("\n").split("\n")
    if not lines[0].startswith("## Bekleme kuralı"):
        raise Stop(f"Kural dosyası beklenen başlıkla başlamıyor: {RULE_FILE}")
    if sum(1 for line in lines if line.startswith("## ")) != 1:
        raise Stop("Kural dosyasında tek bir ## başlığı olmalı.")
    return lines


def read_agents(api_url, company_id, token):
    url = f"{api_url.rstrip('/')}/api/companies/{quote(company_id, safe='')}/agents"
    request = Request(url, method="GET")
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    with urlopen(request, timeout=30) as response:
        agents = json.load(response)
    if not isinstance(agents, list) or not agents:
        raise Stop("Ajan listesi boş ya da liste değil.")
    return agents


def resolve_targets(agents, root, company_id):
    """Return (agent, path) pairs. Raise Stop if any path is unsafe."""
    real_root = os.path.realpath(root)
    if not os.path.isdir(real_root):
        raise Stop(f"Ajan kökü bulunamadı: {root}")
    seen = set()
    targets = []
    for agent in agents:
        agent_id = agent.get("id") if isinstance(agent, dict) else None
        if not isinstance(agent_id, str) or not UUID_RE.match(agent_id):
            raise Stop(f"Geçersiz ajan kimliği: {agent_id!r}")
        if agent_id in seen:
            raise Stop(f"Ajan kimliği iki kez geçiyor: {agent_id}")
        seen.add(agent_id)
        if agent.get("companyId") != company_id:
            raise Stop(f"Ajan başka bir şirkete ait: {agent_id}")
        agent_dir = os.path.join(real_root, agent_id)
        config = agent.get("adapterConfig") or {}
        path = config.get("instructionsFilePath") or os.path.join(agent_dir, "instructions", "AGENTS.md")
        if not isinstance(path, str) or not os.path.isabs(path):
            raise Stop(f"Ajan dosya yolu mutlak değil: {agent_id}")
        if os.path.normpath(path) != path:
            raise Stop(f"Yolda '..' ya da fazla ayraç var, reddedildi: {path}")
        rel = None
        for base in (real_root, os.path.abspath(root)):
            if os.path.commonpath([path, base]) == base:
                rel = os.path.relpath(path, base)
                break
        parts = rel.split(os.sep) if rel else []
        if len(parts) < 2 or parts[0] != agent_id:
            raise Stop(f"Hedef ajan klasörünün dışında: {path}")
        probe = real_root
        for part in parts:
            probe = os.path.join(probe, part)
            if os.path.islink(probe):
                raise Stop(f"Yolda symlink var, reddedildi: {path}")
        real = os.path.realpath(path)
        if real != probe or os.path.commonpath([real, agent_dir]) != agent_dir:
            raise Stop(f"Hedef ajan klasörünün dışında: {path}")
        if not os.path.isfile(real):
            raise Stop(f"Ajan dosyası yok: {path}")
        targets.append((agent, real))
    return targets


def sections(lines):
    """Map level-2 headings outside code fences to (start, end) line indexes."""
    heads = []
    fence = False
    for i, line in enumerate(lines):
        if line.startswith("```") or line.startswith("~~~"):
            fence = not fence
        elif not fence and (line.startswith("## ") or line.startswith("# ")):
            heads.append(i)
    result = {}
    for n, start in enumerate(heads):
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        title = lines[start]
        if title.startswith("## ") and title not in result:
            result[title] = (start, end)
    return result


def transform(text, rule):
    """Return (status, new_text). Status is zaten-var, eslesme-yok or eklenecek."""
    lines = text.split("\n")
    found = sections(lines)
    if rule[0] in found:
        return "zaten-var", text
    if DEVRI_HEADING in found:
        start, end = found[DEVRI_HEADING]
        hits = [i for i in range(start, end) if lines[i] == OLD_LINE]
        if len(hits) != 1:
            return "eslesme-yok", text
        lines[hits[0]] = NEW_LINE
        anchor_end = end
    elif HERKES_HEADING in found:
        anchor_end = found[HERKES_HEADING][1]
    else:
        anchor_end = len(lines)
    k = anchor_end
    while k > 0 and lines[k - 1] == "":
        k -= 1
    if k == len(lines):
        # File has no trailing newline: keep the block separated and end with one.
        new = lines[:k] + [""] + rule + [""]
    else:
        new = lines[:k] + [""] + rule + lines[k:]
    return "eklenecek", "\n".join(new)


def check_backup_dir(path):
    probe = os.path.realpath(path)
    while True:
        if os.path.exists(os.path.join(probe, ".git")):
            raise Stop(f"Yedek klasörü bir Git deposunun içinde: {path}")
        parent = os.path.dirname(probe)
        if parent == probe:
            return
        probe = parent


def write_file(path, agent_id, new_text, backup_dir):
    mode = stat.S_IMODE(os.lstat(path).st_mode)
    os.makedirs(backup_dir, mode=0o700, exist_ok=True)
    backup = os.path.join(backup_dir, f"{agent_id}-AGENTS.md")
    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out, open(path, "rb") as src:
        shutil.copyfileobj(src, out)
        out.flush()
        os.fsync(out.fileno())
    os.chmod(backup, 0o600)
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".AGENTS.md.", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as out:
            out.write(new_text)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(tmp, mode)
        if os.path.islink(path):
            raise Stop(f"Hedef yazma sırasında symlink oldu: {path}")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    home = os.path.expanduser("~")
    parser = argparse.ArgumentParser(description="Bekleme kuralı bölümünü ajan dosyalarına ekler.")
    parser.add_argument("--url", default=os.environ.get("PAPERCLIP_API_URL", "http://127.0.0.1:3100"))
    parser.add_argument("--sirket", default=os.environ.get("PAPERCLIP_COMPANY_ID"))
    parser.add_argument("--ajan-koku", help="Ajan klasörlerinin kökü. Hedefler yine API listesinden gelir.")
    parser.add_argument("--yedek-klasoru", help="Yedeklerin yazılacağı klasör. Git deposunun dışında olmalı.")
    parser.add_argument("--fark", action="store_true", help="Her dosyanın farkını göster.")
    parser.add_argument("--yaz", action="store_true", help="Dosyaları gerçekten değiştir.")
    args = parser.parse_args(argv)
    if not args.sirket:
        parser.error("--sirket ya da PAPERCLIP_COMPANY_ID gerekli.")
    instance = os.path.join(home, ".paperclip", "instances", "default")
    root = args.ajan_koku or os.path.join(instance, "companies", args.sirket, "agents")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = args.yedek_klasoru or os.path.join(instance, "yedekler", "bekleme-kurali", stamp)

    try:
        rule = read_rule()
        agents = read_agents(args.url, args.sirket, os.environ.get("PAPERCLIP_API_KEY"))
        targets = resolve_targets(agents, root, args.sirket)
        if args.yaz:
            check_backup_dir(backup_dir)
        plans = []
        for agent, path in targets:
            with open(path, encoding="utf-8", newline="") as fh:
                text = fh.read()
            status, new_text = transform(text, rule)
            plans.append((agent, path, status, text, new_text))
    except Stop as exc:
        print(f"DURDU: {exc}", file=sys.stderr)
        print("Hiçbir dosya değişmedi.", file=sys.stderr)
        return 1

    print("YAZMA KİPİ" if args.yaz else "DENEME KİPİ: hiçbir dosya değişmez. Yazmak için --yaz verin.")
    print(f"Hedef sayısı: {len(plans)}")
    counts = {}
    for agent, path, status, text, new_text in plans:
        shown = status
        if status == "eklenecek" and args.yaz:
            write_file(path, agent["id"], new_text, backup_dir)
            shown = "eklendi"
        counts[shown] = counts.get(shown, 0) + 1
        print(f"{shown}\t{agent.get('name', '')}\t{agent['id']}\t{path}")
        if args.fark and status == "eklenecek":
            sys.stdout.writelines(difflib.unified_diff(
                text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                fromfile=f"{agent['id']}/eski", tofile=f"{agent['id']}/yeni"))
    print("Özet: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"Atlanan dosya sayısı: {counts.get('eslesme-yok', 0)}")
    if args.yaz and counts.get("eklendi"):
        print(f"Yedek klasörü: {backup_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
