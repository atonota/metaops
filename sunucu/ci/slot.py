"""Her sanal makine için yeni bir GitHub kaydı ve boş yazma katmanı hazırla."""

import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path("/var/lib/b3d-ci")
REPOS = {"cc": "corecore", "web": "corecore-web"}
LABEL = "b3d-ci-v1"


def repository(slot: str) -> str:
    match = re.fullmatch(r"(cc|web)-[1-6]", slot)
    if not match:
        raise ValueError("Geçersiz iş yuvası")
    return REPOS[match.group(1)]


def api(repo: str, suffix: str, method: str, body: dict | None = None) -> bytes:
    command = [
        "/usr/sbin/runuser",
        "-u",
        "happier",
        "--",
        "/usr/local/bin/happier-gh",
        "api",
        "-X",
        method,
        f"repos/atonota/{repo}/actions/runners/{suffix}",
    ]
    if body:
        command += ["--input", "-"]
    res = subprocess.run(
        command,
        input=json.dumps(body).encode() if body else b"",
        cwd="/var/lib/happier",
        capture_output=True,
        timeout=40,
        check=False,
    )
    if res.returncode:
        if method == "DELETE" and b"HTTP 404" in res.stderr:
            return b""
        code = re.search(rb"HTTP [0-9]{3}", res.stderr)
        raise RuntimeError(
            f"GitHub {method} {code[0].decode() if code else 'erişilemedi'}"
        )
    return res.stdout


def remove(slot: str, directory: Path) -> None:
    record = directory / "id"
    if record.exists():
        api(repository(slot), str(int(record.read_text())), "DELETE")
        record.unlink()
    for name in ("job", "disk.qcow2"):
        (directory / name).unlink(missing_ok=True)


def boot_data(response: dict, repo: str) -> bytes:
    runner = response["runner"]
    data = response["encoded_jit_config"].encode("ascii")
    bundle = json.loads(base64.b64decode(data, validate=True))
    config = json.loads(base64.b64decode(bundle[".runner"], validate=True))
    if (
        str(config["Ephemeral"]) != "True"
        or int(config["AgentId"]) != runner["id"]
        or config["AgentName"] != runner["name"]
        or config["GitHubUrl"] != f"https://github.com/atonota/{repo}"
        or LABEL not in {item["name"] for item in runner["labels"]}
    ):
        raise ValueError("Tek kullanımlık kayıt doğrulanamadı")
    return data + bytes(-len(data) % 512)


def check_policy() -> None:
    current = subprocess.check_output(
        ["/usr/sbin/nft", "-s", "list", "table", "inet", "b3d_ci"]
    )
    if (
        current != Path("/run/b3d-ci-policy").read_bytes()
        or b"jump guest" not in current
    ):
        raise RuntimeError("Ağ kuralları değişti")


def await_ready(slot: str, directory: Path) -> None:
    record = (directory / "id").read_text()
    deadline = time.monotonic() + 180
    while True:
        try:
            info = json.loads(api(repository(slot), str(int(record)), "GET"))
        except (RuntimeError, subprocess.TimeoutExpired):
            # API yanıtı yoksa işin boşta olduğunu varsayma.
            if time.monotonic() >= deadline:
                print("GitHub durumu alınamadı. Makine korunuyor.", file=sys.stderr)
                return
        else:
            if info["busy"] or info["status"] == "online":
                return
            if time.monotonic() >= deadline and info["status"] == "offline":
                raise RuntimeError("Makine bağlantı kuramadı")
        time.sleep(10)


def prepare(slot: str, directory: Path) -> None:
    repo = repository(slot)
    if shutil.disk_usage(BASE).free < 90 * 1024**3:
        raise RuntimeError("Diskte yer az")
    check_policy()
    disk = directory / "disk.qcow2"
    subprocess.run(
        [
            "/usr/bin/qemu-img",
            "create",
            "-q",
            "-f",
            "qcow2",
            "-F",
            "qcow2",
            "-b",
            str(BASE / "base-v4.qcow2"),
            str(disk),
        ],
        check=True,
    )
    shutil.chown(disk, user="b3d-ci", group="b3d-ci")
    response = json.loads(
        api(
            repo,
            "generate-jitconfig",
            "POST",
            {
                "name": f"b3d-{slot}-{secrets.token_hex(5)}",
                "runner_group_id": 1,
                "labels": [LABEL],
                "work_folder": "_work",
            },
        )
    )
    runner = response["runner"]
    (directory / "id").write_text(str(int(runner["id"])))
    job = directory / "job"
    job.write_bytes(boot_data(response, repo))
    shutil.chown(job, group="b3d-ci")
    job.chmod(0o440)


def main(action: str, slot: str) -> None:
    os.umask(0o077)
    repository(slot)
    directory = BASE / slot
    if action == "ready":
        await_ready(slot, directory)
        return
    directory.mkdir(exist_ok=True)
    shutil.chown(directory, group="b3d-ci")
    directory.chmod(0o750)
    remove(slot, directory)
    if action == "prepare":
        prepare(slot, directory)


if __name__ == "__main__":
    main(*sys.argv[1:])
