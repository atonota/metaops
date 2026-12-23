"""Activity: run one Claude agent for one task and read its result.

Each task gets its own folder under TQ_CALISMA_KOK. The agent's full output
goes to cikti.log there and the parsed result to sonuc.json.
"""

import contextlib
import json
import os
import re
import signal
import subprocess
import time

from temporalio import activity

import kuyruk
import urun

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


def _canli_pid(pid_yolu):
    """PID of a still running agent from an earlier attempt, else None."""
    try:
        with open(pid_yolu) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        return pid
    return pid


def _bitmis_sonuc(log_yolu):
    try:
        with open(log_yolu, encoding="utf-8", errors="replace") as f:
            return kuyruk.sonuc_oku(f.read())["tur"] in ("pr", "gereksiz", "engel", "yerel", "kapsam_disi")
    except OSError:
        return False


def _devral(pid, baslangic):
    while _canli_pid_mi(pid):
        if _iptal_mi() or time.time() - baslangic > AZAMI_SURE:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
            break
        _kalp_atisi()
        time.sleep(KONTROL_SN)
    return None


def _canli_pid_mi(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _urun_izinleri(kimlik):
    """Non-interactive permissions apply only to a single product worker."""
    repo = urun.depo(kimlik)
    branch = "task/" + kimlik.removesuffix("-ci").lower()
    folder = repo.split("/")[1]
    commands = [
        f"git clone https://github.com/{repo}.git", f"gh repo clone {repo}",
        f"cd {folder}", "pwd", "ls *", "rg *", "git status *", "git diff *", "git log *",
        "git show *", "git rev-parse *", "git ls-files *", "git branch --list *",
        "git remote -v", "git fetch origin", f"git switch {branch}",
        f"git switch -c {branch}", f"git switch -c {branch} origin/main",
        "git add *", "git commit -m *", f"git push -u origin {branch}",
        f"git push origin {branch}", "gh pr list *", "gh pr view *", "gh pr diff *",
        "gh pr checks *", f"gh pr create --base main --head {branch} *",
        "gh run view *", "node --test *", "npm test *", "npm run build", "npm run lint",
        "pytest *", "bench run-tests *",
    ]
    if kimlik.endswith("-ci"):
        commands.append(f"gh pr checkout https://github.com/{repo}/pull/*")
    for python in ("python", "python3", "python3.14"):
        for flags in ("-m", "-B -m", "-I -B -m"):
            for module in ("unittest", "pytest"):
                commands.append(f"{python} {flags} {module} *")
    return [
        "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--disallowedTools", "AskUserQuestion",
        "--allowedTools", "Read", "Glob", "Grep", "Edit", "Write",
        *(f"Bash({command})" for command in commands),
        "--append-system-prompt",
        f"""Bu gözetimsiz bir ürün işidir. Kullanıcıya soru sorma ve yanıt bekleme.
Güvenli teknik kararı kendin ver. Depoyu gerekirse git clone https://github.com/{repo}.git
ile al, cd {folder} ile içine gir. Çalışma klasörünü koru. Git işlemlerinde git switch,
git add ve git commit -m kullan. Yalnız git push -u origin {branch} ile gönder.
Mevcut istek yoksa gh pr create --base main --head {branch} --title ... --body ... kullan.
İzin verilmezse aynı komutu tekrar deneme. Yapılabilen kodu ve testleri bitir.
Gönderim yapılamazsa yerel çalışmayı koru, TQ_SONUC: YEREL satırında konumu ve eksik yetkiyi belirt.
Ana dala gönderme, birleştirme veya dağıtım yapma.""",
    ]


def _baslat(gorev, hesap, klasor, log_yolu, pid_yolu, baslangic, claude, hesap_kok):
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
            "--strict-mcp-config",
            "--max-turns",
            "300",
        ]
        if gorev["kimlik"].startswith(("CC-", "ID-")):
            args.extend(_urun_izinleri(gorev["kimlik"]))
        girdi = istem
    for ad in ("GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"):
        ortam.pop(ad, None)
    with open(log_yolu, "w", encoding="utf-8") as log:
        log.write("# %s hesap=%s basladi=%s\n" % (gorev["kimlik"], hesap, time.strftime("%Y-%m-%d %H:%M:%S")))
        log.flush()
        proc = subprocess.Popen(
            args, cwd=klasor, env=ortam, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, text=True
        )
        with open(pid_yolu, "w") as f:
            f.write(str(proc.pid))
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
    return proc.returncode


def ajan_calistir_yerel(gorev, hesap):
    kuyruk.hesaplari_dogrula([hesap])
    claude = _ayar("TQ_CLAUDE_BIN", os.path.join(EV, ".local/bin/claude"))
    hesap_kok = _ayar("TQ_HESAP_KOK", os.path.join(EV, ".config/claude-denetim/accounts"))
    calisma_kok = _ayar("TQ_CALISMA_KOK", os.path.join(EV, "Developer/ajan-calisma/tq"))

    kimlik = gorev["kimlik"]
    eski = re.fullmatch(r"AJA-[0-9]+(?:-ci)?", kimlik)
    if not eski:
        urun.istem(gorev)
    klasor = os.path.join(calisma_kok, gorev["kimlik"].lower())
    os.makedirs(klasor, exist_ok=True)
    pid_yolu = os.path.join(klasor, "ajan.pid")
    log_yolu = os.path.join(klasor, "cikti.log")
    baslangic = time.time()

    eski_pid = _canli_pid(pid_yolu)
    if eski_pid:
        # A worker restart left this agent running. Wait for it instead of starting a second one.
        donus_kodu = _devral(eski_pid, baslangic)
    elif os.path.exists(pid_yolu) and _bitmis_sonuc(log_yolu):
        # The orphan agent finished before this attempt. Use its result.
        donus_kodu = None
    else:
        donus_kodu = _baslat(gorev, hesap, klasor, log_yolu, pid_yolu, baslangic, claude, hesap_kok)
    with contextlib.suppress(FileNotFoundError):
        os.remove(pid_yolu)

    with open(log_yolu, encoding="utf-8", errors="replace") as f:
        cikti = f.read()
    sonuc = kuyruk.sonuc_oku(cikti)
    if donus_kodu not in (0, None) and sonuc["tur"] == "hata":
        sonuc["ayrinti"] = "çıkış kodu %s. %s" % (donus_kodu, sonuc["ayrinti"])
    if sonuc["tur"] == "pr":
        if eski:
            sonuc["etiket"] = _propr_etiketi(sonuc["ayrinti"])
        elif not urun.pr_adresi(kimlik, sonuc["ayrinti"]):
            sonuc = {"tur":"hata", "ayrinti":"Görevin deposu ile PR adresi uyuşmuyor."}
        else:
            sonuc = urun_dogrula(kimlik, sonuc["ayrinti"])
    elif not eski and sonuc["tur"] == "kapsam_disi":
        sonuc = {"tur":"hata", "ayrinti":"Doğrulanmış ürün görevi kapsam dışı olarak kapatılamaz."}
    elif not eski and sonuc["tur"] == "gereksiz":
        if not urun.kanit_var(sonuc["ayrinti"]):
            sonuc = {"tur":"hata", "ayrinti":"İki test ve uygulama dosyası kanıtı eksik."}
    sonuc["sure_dk"] = round((time.time() - baslangic) / 60, 1)
    sonuc["log"] = log_yolu
    with open(os.path.join(klasor, "sonuc.json"), "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)
    return sonuc


def urun_dogrula(kimlik, url):
    if not urun.pr_adresi(kimlik, url):
        return {"tur":"hata", "ayrinti":"Yanlış depo."}
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    try:
        r = subprocess.run([gh, "pr", "view", url, "--json", "headRefName,baseRefName,files,state,isCrossRepository"],
                           capture_output=True, text=True, timeout=60, check=True)
        pr = json.loads(r.stdout)
        if not urun.urun_degisikligi(kimlik, pr):
            return {"tur":"hata", "ayrinti":"Ürün kodu, test veya doğru dal eksik: " + url}
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        return {"tur":"hata", "ayrinti":"PR doğrulanamadı: " + url}
    # Product review is explicit. Do not opt new work into automatic merging.
    return {"tur":"pr", "ayrinti":url, "etiket":False}


def _propr_etiketi(url):
    """Label a queue PR in the queue repository so that ProPR may merge it.

    ProPR merges only a pull request with the "propr" label. A failure is logged and does not
    change the result: the owner can still add the label by hand.
    """
    if not re.fullmatch(r"https://github\.com/%s/pull/\d+" % re.escape(kuyruk.DEPO), url or ""):
        return False
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    try:
        r = subprocess.run([gh, "pr", "edit", url, "--add-label", "propr"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


@activity.defn(name="ajan_calistir")
def ajan_calistir(gorev, hesap):
    return ajan_calistir_yerel(gorev, hesap)
