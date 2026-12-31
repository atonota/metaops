import fcntl
import math
import os
import time
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def kilit(ad):
    kok = os.environ.get("TQ_KILIT")
    if not kok:
        yield
        return
    if Path(ad).name != ad:
        raise ValueError("Geçersiz anahtar.")
    with (Path(kok) / (ad + ".lock")).open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def okuma_sirasi():
    """Reserve a scan slot across the workers sharing the Plane key.

    One slot per 1.5 seconds with eight immediately available after idle
    time. Leave room in the 60/minute budget for claims and results.
    Never keep the file lock during sleep or a network call.
    """
    yol = Path(os.environ["TQ_KILIT"]) / "plane-okuma"
    with kilit("plane-okuma"):
        now = time.time()
        try:
            next_slot = float(yol.read_text())
        except (FileNotFoundError, ValueError):
            next_slot = now
        # A clock correction must not block the entire pool indefinitely.
        if not math.isfinite(next_slot) or next_slot > now + 180:
            next_slot = now
        slot = max(now, next_slot)
        temp = yol.with_suffix(".tmp")
        temp.write_text(str(slot + 1.5))
        temp.replace(yol)
    return max(0.0, slot - 7 * 1.5 - now)


def ortak_oku(key, fetch, ttl, since=0, *, cacheable=bool):
    """Coalesce overlapping reads. Return the start time of the original snapshot."""
    import hashlib
    import json
    import tempfile

    name = "scan-" + hashlib.sha256(key.encode()).hexdigest()
    path = Path(os.environ["TQ_KILIT"]) / name
    with kilit(name):
        now = time.time_ns()
        try:
            start, end, rows = json.loads(path.read_bytes())
            if 0 < start <= end <= now and end >= since and now - end < ttl * 10**9:
                return start, rows
        except (OSError, ValueError, TypeError):
            pass
        rows = fetch()
        if rows is not None and cacheable(rows):
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(json.dumps([now, time.time_ns(), rows], ensure_ascii=False).encode())
            os.replace(f.name, path)
        return now, rows


def paylar():
    import json
    import time

    if not os.environ.get("TQ_KILIT") or not os.environ.get("TQ_PAYLAR"):
        return set()
    try:
        yol = Path(os.environ["TQ_PAYLAR"])
        with yol.open() as f:
            if not 0 <= time.time() - os.fstat(f.fileno()).st_mtime < 150:
                return set()
            ids = json.load(f)
        limit = 9 if os.environ.get("TQ_PLANE_PAY", "").endswith("/9") else 6
        if isinstance(ids, list) and all(type(x) is int and 0 <= x < limit for x in ids):
            return set(ids)
    except (OSError, ValueError):
        pass
    return set()


@contextmanager
def ayir(kimlik, dosyalar, baslangic):
    """Only the claim itself needs serialization. Reject stale overlapping file snapshots."""
    import hashlib
    from contextlib import ExitStack

    with ExitStack() as stack:
        stack.enter_context(kilit("gorev-" + kimlik))
        yollar = []
        for yol in sorted(dosyalar):
            ad = "yol-" + hashlib.sha256(yol.encode()).hexdigest()
            stack.enter_context(kilit(ad))
            tarih = Path(os.environ["TQ_KILIT"]) / ad
            if tarih.exists() and tarih.stat().st_mtime_ns >= baslangic:
                yield False
                return
            yollar.append(tarih)
        try:
            yield True
        finally:
            for tarih in yollar:
                tarih.touch()
