"""Starts the ProPR stack on b3d from /srv/propr/spec.json.

Each container gets its environment from a private env file, so no secret
appears in a process list. Containers restart unless stopped. Run as root:

    python3 -I /srv/propr/baslat.py          start missing containers
    python3 -I /srv/propr/baslat.py durdur   stop the stack (data stays)
"""
import json, os, subprocess, sys

KOK = "/srv/propr"
AG = "propr-net"


def calistir(args, sessiz=False):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0 and not sessiz:
        sys.exit("hata: %s\n%s" % (" ".join(args[:4]), r.stderr.strip()[-400:]))
    return r


def main():
    spec = json.load(open(os.path.join(KOK, "spec.json")))
    if sys.argv[1:] == ["durdur"]:
        for c in reversed(spec):
            calistir(["docker", "stop", c["ad"]], sessiz=True)
        print("ProPR durdu. Veri yerinde.")
        return
    if calistir(["docker", "network", "inspect", AG], sessiz=True).returncode != 0:
        calistir(["docker", "network", "create", AG])
    os.makedirs(os.path.join(KOK, "env"), mode=0o700, exist_ok=True)
    for c in spec:
        if calistir(["docker", "inspect", c["ad"]], sessiz=True).returncode == 0:
            calistir(["docker", "start", c["ad"]])
            print("başladı:", c["ad"])
            continue
        env_yolu = os.path.join(KOK, "env", c["ad"] + ".env")
        fd = os.open(env_yolu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(c["env"]) + "\n")
        args = ["docker", "run", "-d", "--name", c["ad"], "--network", AG, "--restart", "unless-stopped",
                "--env-file", env_yolu]
        for b in c["bag"]:
            kaynak = b.split(":", 1)[0]
            if kaynak.startswith("/") and not os.path.exists(kaynak):
                sys.exit("bağ kaynağı yok: " + kaynak)
            args += ["-v", b]
        for p in c["port"]:
            args += ["-p", p]
        for k, v in c["etiket"].items():
            args += ["--label", "%s=%s" % (k, v)]
        if c["calisma"]:
            args += ["-w", c["calisma"]]
        if c["kullanici"]:
            args += ["-u", c["kullanici"]]
        if c["giris"]:
            args += ["--entrypoint", c["giris"][0]]
        args += [c["resim"]] + c["giris"][1:] + c["komut"]
        calistir(args)
        print("açıldı:", c["ad"])


if __name__ == "__main__":
    main()
