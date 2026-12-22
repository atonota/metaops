"""Activity: run one Claude agent for one task and read its result.

Each task gets its own folder under TQ_CALISMA_KOK. The agent's full output
goes to cikti.log there and the parsed result to sonuc.json.
"""

import json
import os
import subprocess
import time

from temporalio import activity

import kuyruk

EV = os.path.expanduser("~")
AZAMI_SURE = 4 * 3600
KONTROL_SN = 30


def _ayar(ad, varsayilan):
    return os.environ.get(ad) or varsayilan


def _kalp_atisi():
    activity.heartbeat()


def _iptal_mi():
    try:
        return activity.is_cancelled()
    except RuntimeError:
        return False


def _agy_hazirla(istem, model):
    """Environment and arguments for an Antigravity run.

    agy keeps its login under HOME, so HOME points to the allowed account's
    folder. Git, gh and Docker settings still come from the real home. The gh
    token is read here and passed only in the environment, never in argv.
    """
    agy = _ayar("TQ_AGY_BIN", os.path.join(EV, ".gemini/bin/agy"))
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    agy_ev = _ayar("TQ_AGY_EV", os.path.join(EV, ".config/claude-denetim/agy-hesaplar/yonetim"))
    belirtec = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    ortam = dict(
        os.environ,
        HOME=agy_ev,
        GIT_CONFIG_GLOBAL=os.path.join(EV, ".gitconfig"),
        GH_CONFIG_DIR=os.path.join(EV, ".config/gh"),
        GH_TOKEN=belirtec,
        DOCKER_CONFIG=os.path.join(EV, ".docker"),
    )
    args = [agy, "-p", istem, "--model", model, "--mode", "auto", "--output-format", "text"]
    return ortam, args, None


def ajan_calistir_yerel(gorev, hesap):
    kuyruk.hesaplari_dogrula([hesap])
    claude = _ayar("TQ_CLAUDE_BIN", os.path.join(EV, ".local/bin/claude"))
    hesap_kok = _ayar("TQ_HESAP_KOK", os.path.join(EV, ".config/claude-denetim/accounts"))
    calisma_kok = _ayar("TQ_CALISMA_KOK", os.path.join(EV, "Developer/ajan-calisma/tq"))

    klasor = os.path.join(calisma_kok, gorev["kimlik"].lower())
    os.makedirs(klasor, exist_ok=True)
    istem = kuyruk.istem_yaz(gorev)
    model = kuyruk.agy_modeli(hesap)
    if model:
        ortam, args, girdi = _agy_hazirla(istem, model)
    else:
        ortam = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(hesap_kok, hesap))
        args = [
            claude,
            "-p",
            "--output-format",
            "text",
            "--dangerously-skip-permissions",
            "--strict-mcp-config",
            "--max-turns",
            "300",
        ]
        girdi = istem
    for ad in ("GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"):
        ortam.pop(ad, None)
    log_yolu = os.path.join(klasor, "cikti.log")
    baslangic = time.time()
    with open(log_yolu, "w", encoding="utf-8") as log:
        log.write("# %s hesap=%s basladi=%s\n" % (gorev["kimlik"], hesap, time.strftime("%Y-%m-%d %H:%M:%S")))
        log.flush()
        proc = subprocess.Popen(
            args, cwd=klasor, env=ortam, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, text=True
        )
        if girdi:
            proc.stdin.write(girdi)
        proc.stdin.close()
        while True:
            try:
                proc.wait(timeout=KONTROL_SN)
                break
            except subprocess.TimeoutExpired:
                pass
            if _iptal_mi() or time.time() - baslangic > AZAMI_SURE:
                proc.kill()
                proc.wait()
                break
            _kalp_atisi()

    with open(log_yolu, encoding="utf-8", errors="replace") as f:
        cikti = f.read()
    sonuc = kuyruk.sonuc_oku(cikti)
    if proc.returncode not in (0, None) and sonuc["tur"] == "hata":
        sonuc["ayrinti"] = "çıkış kodu %s. %s" % (proc.returncode, sonuc["ayrinti"])
    sonuc["sure_dk"] = round((time.time() - baslangic) / 60, 1)
    sonuc["log"] = log_yolu
    with open(os.path.join(klasor, "sonuc.json"), "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)
    return sonuc


@activity.defn(name="ajan_calistir")
def ajan_calistir(gorev, hesap):
    return ajan_calistir_yerel(gorev, hesap)
