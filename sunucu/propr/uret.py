"""Builds the b3d ProPR stack spec from the running Mac containers.

Reads `docker inspect` of the Mac ProPR containers and the Mac .env, rewrites
host paths to /srv/propr, raises capacity to 8 and writes two private files:
  out/spec.json   one entry per container (env values included)
  out/propr.env   the .env file the app containers mount
Nothing secret is printed.
"""
import json, os, subprocess, sys

CTX = "colima-propr"
ADLAR = ["propr-redis", "propr-api", "propr-daemon", "propr-worker", "propr-indexing-worker", "propr-ui"]
YOLLAR = [("/Users/w6x/Library/Application Support/ProPR Desktop", "/srv/propr/desktop"),
          ("/Users/w6x/.propr", "/srv/propr/home")]
ENV_DOSYASI = "/Users/w6x/Library/Application Support/ProPR Desktop/local-runtime/.env"
APP = "propr-app-mergiraf:aja7165"
UI = "propr/ui:f9a13635e9d8ffee068e4530ca22f63e965f4087"
# Owner, 23 Aralık 2026: capacity 4 -> 8. The agent-run limit follows, or it caps runs at 3.
DEGIS = {"WORKER_CONCURRENCY": "8", "PROPR_AGENT_RUN_LIMIT": "8",
         "PROPR_UI_PUBLIC_API_URL": "http://localhost:4000"}


def cevir(metin):
    for eski, yeni in YOLLAR:
        metin = metin.replace(eski, yeni)
    return metin


def env_cevir(satirlar):
    out = []
    for e in satirlar:
        k, _, v = e.partition("=")
        if k in DEGIS:
            v = DEGIS[k]
        if "\n" in v:
            sys.exit("çok satırlı değer: " + k)
        out.append(k + "=" + cevir(v))
    return out


def main():
    os.makedirs("out", mode=0o700, exist_ok=True)
    spec = []
    for ad in ADLAR:
        d = json.loads(subprocess.run(["docker", "--context", CTX, "inspect", ad], capture_output=True,
                                      text=True, check=True).stdout)[0]
        c, h = d["Config"], d["HostConfig"]
        resim = c["Image"]
        if ad == "propr-ui":
            resim = UI
        elif ad != "propr-redis":
            resim = APP
        portlar = [f"{b['HostIp']}:{b['HostPort']}:{p.split('/')[0]}" for p, bs in (h.get("PortBindings") or {}).items() for b in bs]
        spec.append({
            "ad": ad, "resim": resim, "giris": c.get("Entrypoint") or [], "komut": c.get("Cmd") or [],
            "env": env_cevir([e for e in c.get("Env") or [] if not e.startswith("PATH=")]),
            "bag": [cevir(b) for b in h.get("Binds") or []], "port": portlar,
            "etiket": {k: v for k, v in (c.get("Labels") or {}).items() if k.startswith("propr.")},
            "calisma": c.get("WorkingDir") or "", "kullanici": c.get("User") or "",
        })
    with open("out/spec.json", "w") as f:
        json.dump(spec, f)
    os.chmod("out/spec.json", 0o600)
    satirlar = []
    with open(ENV_DOSYASI) as f:
        for satir in f.read().splitlines():
            k, esit, v = satir.partition("=")
            if esit and not satir.lstrip().startswith("#") and k.strip() in DEGIS:
                satir = k + "=" + DEGIS[k.strip()]
            satirlar.append(cevir(satir))
    with open("out/propr.env", "w") as f:
        f.write("\n".join(satirlar) + "\n")
    os.chmod("out/propr.env", 0o600)
    for s in spec:
        print(s["ad"], s["resim"], len(s["env"]), "değişken,", len(s["bag"]), "bağ,", s["port"])


if __name__ == "__main__":
    main()
