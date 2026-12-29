import fcntl
import os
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
