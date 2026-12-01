#!/usr/bin/env python3
"""On-duty check for the Claude account pool ("nobet").

The owner decided on 30 Nov 2026 that this duty belongs to a Team SAFe agent
and must not depend on the orchestrator's desktop session. The agent runs this
file in the foreground at the start of a run:

    python3 -I <metaops>/nobet/nobet.py

One run does five things and then exits:

  1. Reports the cap of the owner's account (pool name 01). It only reads the
     pool's 01.olcum and 01.dolu files. It never measures, closes or opens the
     account; the pool does that (design AJA-4267, section 2).
  2. Declines "Connect Anthropic" cards that a usage limit caused.
  3. Releases agents that Paperclip parked although the pool has a free account.
  4. Reads runs through the Paperclip API with a time limit. It cancels stale
     running records whose local process is gone and logs each cancellation.
  5. Prints the state of the pool.

The file does real work at most once in ten minutes; a sooner call returns at
once. Lines that start with "DİKKAT" tell the agent what to do next.
It creates no scheduled job and leaves no background process.

Environment: NOBET_DURUM_DIR (state, lock and log), CLAUDE_HAVUZ_DIR (pool
folder; its durum/ holds the markers), NOBET_SINIR (cap shown, default 0.58),
NOBET_HESAPLAR (accounts, default "01 02 03 04 05 06"), OLU_CALISMA_MIN_SANIYE
(minimum age of a dead record, default 180), OLU_CALISMA_SURE (time limit of
that step in seconds, default 120) and the variables of paperclip_baglanti.py.
"""
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paperclip_baglanti as pc  # noqa: E402

MIN_GAP = 600
DEFAULT_HAVUZ = os.path.join("~", ".config", "claude-denetim", "paperclip", "claude-havuz")
MODELS = ("claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5")
say = pc.log


def load(name):
    spec = importlib.util.spec_from_file_location("nobet_" + name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state_file():
    return os.path.join(pc.durum_dir(), "nobet-durum.json")


def read_state():
    try:
        with open(state_file(), encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def write_state(state):
    path = state_file()
    with open(path + ".tmp", "w", encoding="utf-8") as handle:
        json.dump(state, handle)
    os.replace(path + ".tmp", path)


def pool_state_dir():
    return os.path.join(os.path.expanduser(os.environ.get("CLAUDE_HAVUZ_DIR") or DEFAULT_HAVUZ), "durum")


def cap():
    return float(os.environ.get("NOBET_SINIR") or 0.58)


def accounts():
    return (os.environ.get("NOBET_HESAPLAR") or "01 02 03 04 05 06").split()


def marker(name):
    try:
        with open(os.path.join(pool_state_dir(), name), encoding="utf-8") as handle:
            return int(float(handle.read().strip()))
    except (OSError, ValueError):
        return 0


def read_measurement():
    """Return the pool's 01.olcum as a dict, None when missing; ValueError when broken.

    Expected form: {"oran": 0.42, "yenilenme": <epoch seconds>, "durum": "allowed"}.
    """
    path = os.path.join(pool_state_dir(), "01.olcum")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as err:
        raise ValueError(str(err))
    if not isinstance(data, dict) or not isinstance(data.get("oran"), (int, float)):
        raise ValueError("oran alanı yok")
    return data


def cap_step(state):
    now = time.time()
    closed = marker("01.dolu")
    if closed > now:
        say("Proje sahibinin hesabı (01) ajanlara kapalı. Açılış: %s."
            % time.strftime("%d.%m %H.%M", time.localtime(closed)))
        return
    try:
        data = read_measurement()
    except ValueError:
        say("DİKKAT: Proje sahibinin hesabının ölçüm dosyası okunamadı. Bu durumu nöbet işine yazın.")
        return
    if data is None:
        say("Proje sahibinin hesabı için ölçüm yok. Havuz henüz ölçüm yazmadı.")
        return
    used = float(data["oran"])
    say("Proje sahibinin hesabı: haftalık kota yüzde %d dolu. Sınır yüzde %d." % (round(used * 100), round(cap() * 100)))
    if used >= cap() or data.get("durum") == "rejected":
        say("DİKKAT: Hesap sınırda ama havuz kapatmamış. Bu durumu nöbet işine yazın. Hesabı siz açmayın ve kapatmayın.")


def cards_step(state):
    cards = load("baglanti_karti_reddet")
    if cards.main() != 0:
        say("DİKKAT: Kullanım sınırı dışında bir nedenle açılmış bağlantı kartı var. Kartı okuyun ve nöbet işine yazın.")


def release_step(state):
    busy = subprocess.run(["pgrep", "-f", "kota_beklemesi_ac.py"], capture_output=True).returncode == 0
    if busy:
        say("Bekletilen ajanları açan betik zaten çalışıyor. Bu adım atlandı.")
        return
    opener = load("kota_beklemesi_ac")
    opener.main(tries=int(os.environ.get("KOTA_AC_DENEME") or 1),
                wait_seconds=int(os.environ.get("KOTA_AC_SURE") or 330))


def dead_run_step(state):
    """Cancel only stale running records with a verified missing local PID."""
    try:
        closed = close_dead_runs()
    except (OSError, ValueError, RuntimeError) as err:
        say("DİKKAT: Ölü çalışma adımı durdu. %s" % str(err)[:160])
        return
    if not closed:
        say("Kapatılacak ölü çalışma kaydı yok.")


def missing_process(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def close_dead_runs():
    # The local PID check only applies when Paperclip runs on the same host.
    if urlsplit(pc.api_base()).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Paperclip ile nöbet aynı makinede çalışmalıdır.")

    runs_api = load("kota_beklemesi_ac")
    company = os.environ.get("PAPERCLIP_COMPANY_ID")
    minimum_age = int(os.environ.get("OLU_CALISMA_MIN_SANIYE") or 180)
    deadline = time.monotonic() + int(os.environ.get("OLU_CALISMA_SURE") or 120)

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("Ölü çalışma adımı süre sınırına ulaştı.")
        return min(seconds, 40)

    def read_json(path, expected):
        status, data = pc.get(path, timeout=remaining())
        if status != 200 or not isinstance(data, expected):
            raise RuntimeError(f"Paperclip kaydı okunamadı (HTTP {status}).")
        return data

    closed = 0
    for agent, name in runs_api.company_agents(company, read_json).items():
        for run in runs_api.agent_runs(company, agent, read_json):
            pid = run.get("processPid")
            if run["status"] != "running" or type(pid) is not int or pid <= 0:
                continue
            started = runs_api.parse_date(run.get("processStartedAt") or run.get("startedAt"))
            if started is None or (datetime.now(timezone.utc) - started).total_seconds() < minimum_age:
                continue
            if not missing_process(pid):
                continue

            path = f"/heartbeat-runs/{run['id']}"
            current = read_json(path, dict)
            fields = ("id", "status", "processPid", "processStartedAt", "startedAt")
            if (not runs_api.run_matches(current, company, agent)
                    or any(current.get(field) != run.get(field) for field in fields)
                    or not missing_process(pid)):
                continue
            status, _ = pc.post(path + "/cancel", timeout=remaining())
            if status not in (200, 202, 204):
                say(f"DİKKAT: {name} için {run['id']} kaydı kapanmadı (HTTP {status}).")
                continue
            closed += 1
            say(f"Ölü çalışma kaydı kapatıldı: {name} ({run['id']})")
    return closed


def pool_step(state):
    now = time.time()
    open_any = False
    for account in accounts():
        whole = marker(account + ".dolu")
        if whole > now:
            say("Hesap %s kapalı. Açılış: %s." % (account, time.strftime("%d.%m %H.%M", time.localtime(whole))))
            continue
        free = [m.replace("claude-", "") for m in MODELS if marker("%s-%s.dolu" % (account, m)) <= now]
        if free:
            open_any = True
        say("Hesap %s açık. Kullanılabilen modeller: %s." % (account, ", ".join(free) or "yok"))
    if not open_any:
        say("DİKKAT: Bütün Claude hesapları dolu. Proje sahibine bir soru kartı açın ve durumu bildirin.")


STEPS = (cap_step, cards_step, release_step, dead_run_step, pool_step)


def main(argv=None, steps=None):
    argv = sys.argv[1:] if argv is None else argv
    # Agents may run with no locale; the messages are Turkish, so force UTF-8 on the output.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    with open(os.path.join(pc.durum_dir(), ".kilit"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Başka bir nöbet koşusu sürüyor. Şimdi gerek yok.")
            return 0
        state = read_state()
        since = time.time() - state.get("son", 0)
        if since < MIN_GAP and "--zorla" not in argv:
            print("Son nöbet %d dakika önce yapıldı. Şimdi gerek yok." % int(since // 60))
            return 0
        state["son"] = time.time()
        write_state(state)
        say("Nöbet başladı.")
        for step in (STEPS if steps is None else steps):
            try:
                step(state)
            except Exception as err:  # one failing step must not hide the others
                say("DİKKAT: %s adımı hata verdi: %s. Hatayı nöbet işine yazın." % (step.__name__, str(err)[:160]))
        write_state(state)
        say("Nöbet bitti.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
