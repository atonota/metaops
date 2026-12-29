"""Activity: run one agent for one task and read its result.

Each task gets its own folder under TQ_CALISMA_KOK. The agent's full output
goes to cikti.log there and the parsed result to sonuc.json.
"""

import contextlib
import json
import os
import re
import signal
import subprocess
import tempfile
import time

from temporalio import activity

import kuyruk
import urun
import onayli

EV = os.path.expanduser("~")
AZAMI_SURE = 4 * 3600
KONTROL_SN = 30
# codex-02.sh writes this before Codex starts when its account check does not pass.
CODEX_HAZIR_DEGIL_RE = re.compile("Codex abonelik kotası yeni görev için uygun değil")


def _ayar(ad, varsayilan):
    return os.environ.get(ad) or varsayilan


def _kalp_atisi():
    activity.heartbeat()


def _iptal_mi():
    try:
        return activity.is_cancelled()
    except RuntimeError:
        return False


def _ensure_agy_keychain(home):
    """Give an agy account folder its own unlocked keychain.

    macOS looks for the keychain under HOME. In an account folder there is none,
    so every token save opens a "Keychain Not Found" dialog on the user's screen.
    A keychain is also locked again after a restart. The password is empty: agy
    already keeps the same token in a file readable only by the user. The user's
    own login keychain is never touched. Best effort: agy still works without it.
    """
    if not os.path.isdir(home) or os.path.realpath(home) == os.path.realpath(EV):
        return
    security = _ayar("TQ_SECURITY_BIN", "/usr/bin/security")
    keychain = os.path.join(home, "Library", "Keychains", "login.keychain-db")

    def run(*args):
        return subprocess.run(
            [security, *args], env=dict(os.environ, HOME=home), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        ).returncode

    try:
        if not os.path.exists(keychain):
            os.makedirs(os.path.dirname(keychain), mode=0o700, exist_ok=True)
            if run("create-keychain", "-p", "", keychain) != 0:
                return
            run("set-keychain-settings", keychain)
            run("default-keychain", "-d", "user", "-s", keychain)
            run("list-keychains", "-d", "user", "-s", keychain)
        run("unlock-keychain", "-p", "", keychain)
    except (OSError, subprocess.SubprocessError):
        pass


# Under heavy load the status check can take far longer than usual. A slow or
# failed check is retried, so a busy machine does not count as a missing login.
AGY_DURUM_SURESI = 30
AGY_DURUM_DENEME = 3


def _agy_kimlik(agy, ev):
    _ensure_agy_keychain(ev)
    for deneme in range(AGY_DURUM_DENEME):
        if deneme:
            time.sleep(2 * deneme)
        try:
            result = subprocess.run(
                [agy, "login", "--status"], env=dict(os.environ, HOME=ev),
                capture_output=True, text=True, check=True, timeout=AGY_DURUM_SURESI,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        match = re.search(r"^Signed in as (\S+@\S+) ", result.stdout, re.M)
        return match[1].casefold() if match else None
    return None


def _agy_ev(ikinci=False, *, idpass=False):
    ev = _ayar("TQ_AGY_EV", os.path.join(EV, ".config/claude-denetim/agy-hesaplar/yonetim"))
    root = os.path.dirname(os.path.normpath(ev))
    diger = os.path.join(root, "idpass-ikinci")
    kimlikler = os.path.join(root, "idpass-hesaplar.txt")
    if not ikinci:
        if not idpass and os.environ.get("TQ_PLANE_PROJE") != "idpass":
            return ev
        if not os.path.lexists(kimlikler) and not os.path.lexists(diger):
            return ev
    elif not os.path.isdir(diger) or os.path.realpath(ev) == os.path.realpath(diger):
        return None
    try:
        with open(kimlikler, encoding="utf-8") as dosya:
            bir, iki = dosya.read().casefold().split()
    except (OSError, ValueError):
        return None
    agy = _ayar("TQ_AGY_BIN", os.path.join(EV, ".gemini/bin/agy"))
    profil, beklenen = (diger, iki) if ikinci else (ev, bir)
    return profil if bir != iki and _agy_kimlik(agy, profil) == beklenen else None


def plane_secimi(proje, secim):
    hesaplar = kuyruk.plane_hesaplari(proje, secim)
    if proje != "idpass":
        return hesaplar
    if secim is None:
        hesaplar.append(kuyruk.IDPASS_AGY)
    for hesap in ("agy-gemini", kuyruk.IDPASS_AGY):
        if hesap in hesaplar and not _agy_ev(ikinci=hesap == kuyruk.IDPASS_AGY, idpass=True):
            if secim is not None:
                raise ValueError("Antigravity hesabını doğrulayamadım.")
            hesaplar.remove(hesap)
    return hesaplar


def _agy_hazirla(istem, model, hesap):
    """Environment and arguments for an Antigravity run.

    agy keeps its login under HOME, so HOME points to the allowed account's
    folder. Git, gh and Docker settings still come from the real home. The gh
    token is read here and passed only in the environment, never in argv.
    """
    agy = _ayar("TQ_AGY_BIN", os.path.join(EV, ".gemini/bin/agy"))
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    agy_ev = _agy_ev(ikinci=hesap == kuyruk.IDPASS_AGY)
    if not agy_ev:
        raise ValueError("Antigravity hesabını doğrulayamadım.")
    _ensure_agy_keychain(agy_ev)
    belirtec = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    ortam = dict(
        os.environ,
        HOME=agy_ev,
        GIT_CONFIG_GLOBAL=os.path.join(EV, ".gitconfig"),
        GH_CONFIG_DIR=os.path.join(EV, ".config/gh"),
        GH_TOKEN=belirtec,
        DOCKER_CONFIG=os.path.join(EV, ".docker"),
    )
    # Headless agy cannot ask for a tool permission and denies it. The Claude
    # path skips permission prompts the same way.
    args = [agy, "-p", istem, "--model", model, "--mode", "auto", "--output-format", "text",
            "--dangerously-skip-permissions"]
    return ortam, args, None


def _canli_pid(pid_yolu):
    """PID of a still running agent from an earlier attempt, else None."""
    try:
        with open(pid_yolu) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    return pid if _canli_pid_mi(pid) else None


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
    # A finished child keeps its pid until its parent waits for it. An earlier attempt of
    # this worker may have left such a child, and it must not count as a running agent.
    with contextlib.suppress(ChildProcessError):
        if os.waitpid(pid, os.WNOHANG)[0] == pid:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def browser_test_port(task_id):
    """One fixed port per task. Agents in one container would otherwise test each other's build."""
    product, _, number = task_id.partition("-")
    base = {"CW": 20000, "CC": 24000, "ID": 28000}.get(product, 16000)
    return base + int(re.sub(r"\D", "", number) or 0) % 4000


def _baslat(gorev, hesap, klasor, log_yolu, pid_yolu, baslangic, claude, hesap_kok):
    release = os.environ.get("TQ_PLANE_PROJE") == "idpass" and os.environ.get("TQ_IDPASS_LISTE")
    if release:
        import idpass_yayin
        istem = idpass_yayin.prompt(gorev)
    else:
        istem = kuyruk.istem_yaz(gorev)
    model = kuyruk.agy_modeli(hesap)
    if model:
        ortam, args, girdi = _agy_hazirla(istem, model, hesap)
    elif hesap == kuyruk.IDPASS_CODEX:
        ortam = {k: v for k, v in os.environ.items()
                 if not k.startswith(("CLAUDE_", "ANTHROPIC_", "CODEX_", "TQ_"))}
        args = [
            os.path.join(EV, ".config/claude-denetim/codex-02.sh"),
            # The CLI pairs automatic review with its workspace-write sandbox.
            "exec", "--ephemeral", "--approve-for-me",
            "--skip-git-repo-check", "-",
        ]
        girdi = istem
    else:
        ortam = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(hesap_kok, hesap))
        args = [
            claude,
            "-p",
            "--output-format",
            "text",
            "--dangerously-skip-permissions",
            "--permission-prompts", "none",
            "--disallowedTools", "AskUserQuestion", "TaskCreate", "TaskUpdate",
            "TodoWrite", "CronCreate", "Bash(gh issue create *)", "Bash(gh project item-create *)",
            "--append-system-prompt",
            "Kullanıcıya soru sorma. Yalnız atanan ürün davranışını ve testlerini tamamla. "
            "Yeni iş, alt görev veya issue oluşturma. Görev tanımını, planı ve kuyruğu değiştirme. "
            "Düzeltmeleri aynı görev dalı ve mevcut değişiklik isteğinde yap.",
            "--strict-mcp-config",
            "--max-turns",
            "300",
        ]
        girdi = istem
    # The child needs repository access, not workflow control settings.
    ortam = {k:v for k,v in ortam.items() if not k.startswith(("TQ_TEMPORAL","TQ_NAMESPACE","TEMPORAL_"))}
    if release:
        ortam = {k: v for k, v in ortam.items() if not k.startswith("TQ_")}
    for ad in ("GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL"):
        ortam.pop(ad, None)
    ortam["E2E_PORT"] = str(browser_test_port(gorev["kimlik"]))
    # Codex repeats the prompt and tool output on stderr. Neither is a result.
    codex = hesap == kuyruk.IDPASS_CODEX
    errors = tempfile.TemporaryFile() if codex else contextlib.nullcontext(subprocess.STDOUT)
    with errors as err, open(log_yolu, "w", encoding="utf-8") as log:
        log.write("# %s hesap=%s basladi=%s\n" % (gorev["kimlik"], hesap, time.strftime("%Y-%m-%d %H:%M:%S")))
        log.flush()
        proc = subprocess.Popen(
            args, cwd=klasor, env=ortam, stdin=subprocess.PIPE, stdout=log, stderr=err, text=True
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
        if codex and proc.returncode:
            log.seek(0)
            log.truncate()
            log.write("# %s hesap=%s çıkış=%s\n" % (gorev["kimlik"], hesap, proc.returncode))
            err.seek(max(0, err.tell() - 4096))
            tail = err.read().decode("utf-8", "replace")
            if kuyruk.AUTH_RE.search(tail):
                log.write("\nnot logged in\n")
            elif kuyruk.LIMIT_RE.search(tail) or CODEX_HAZIR_DEGIL_RE.search(tail):
                log.write("\nusage limit reached\n")
    return proc.returncode


def ajan_calistir_yerel(gorev, hesap):
    # Plane is the task source. The shape is checked here; Plane records who wrote the task.
    urun.gorev_dogrula(gorev)
    proje = os.environ.get("TQ_PLANE_PROJE")
    if proje and urun.depo(gorev["kimlik"]) != "atonota/" + proje:
        raise ValueError("Bu işçi yalnız %s görevini çalıştırır." % proje)
    kuyruk.hesaplari_dogrula([hesap], proje)
    claude = _ayar("TQ_CLAUDE_BIN", os.path.join(EV, ".local/bin/claude"))
    hesap_kok = _ayar("TQ_HESAP_KOK", os.path.join(EV, ".config/claude-denetim/accounts"))
    calisma_kok = _ayar("TQ_CALISMA_KOK", os.path.join(EV, "Developer/ajan-calisma/tq"))

    kimlik = gorev["kimlik"]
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
        if not urun.pr_adresi(kimlik, sonuc["ayrinti"]):
            sonuc = {"tur":"hata", "ayrinti":"Görevin deposu ile PR adresi uyuşmuyor."}
        else:
            sonuc = urun_dogrula(kimlik, sonuc["ayrinti"])
    elif sonuc["tur"] == "kapsam_disi":
        sonuc = {"tur":"hata", "ayrinti":"Doğrulanmış ürün görevi kapsam dışı olarak kapatılamaz."}
    elif sonuc["tur"] == "gereksiz":
        if not urun.kanit_var(sonuc["ayrinti"]):
            sonuc = {"tur":"hata", "ayrinti":"İki test ve uygulama dosyası kanıtı eksik."}
        else:
            neden = ana_dal_kaniti(kimlik, sonuc["ayrinti"])
            if neden:
                sonuc = {"tur":"hata", "ayrinti":neden + " Kanıt: " + sonuc["ayrinti"][:300]}
    sonuc["basladi_sn"] = int(baslangic)
    sonuc["sure_dk"] = round((time.time() - baslangic) / 60, 1)
    sonuc["log"] = log_yolu
    with open(os.path.join(klasor, "sonuc.json"), "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=2)
    return sonuc


def _gh_okuyucu(depo, yol=None):
    """File list of main, or one file's text from main, read with gh."""
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    if yol is None:
        r = subprocess.run([gh, "api", "repos/%s/git/trees/main?recursive=1" % depo, "--jq", "[.tree[].path]"],
                           capture_output=True, text=True, timeout=120, check=True)
        return json.loads(r.stdout)
    r = subprocess.run([gh, "api", "repos/%s/contents/%s?ref=main" % (depo, yol), "-H",
                        "Accept: application/vnd.github.raw"], capture_output=True, text=True, timeout=120)
    return r.stdout if r.returncode == 0 else ""


def ana_dal_kaniti(kimlik, ayrinti, okuyucu=None):
    """None when the files and tests that a "gereksiz" result names are on main, else the reason.

    Owner, 23 Aralık 2026: a task is already done only when its code and tests are on
    main. A test that the agent wrote and did not send is not evidence.
    """
    okuyucu = okuyucu or _gh_okuyucu
    depo = urun.depo(kimlik)
    try:
        agac = okuyucu(depo)
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Ana dal okunamadı."

    def bul(yol):
        if yol in agac:
            return yol
        return next((a for a in agac if a.endswith("/" + yol)), None)

    testler, digerleri, adlar = urun.kanit_parcalari(ayrinti)
    if not testler:
        return "Kanıtta test dosyası yok."
    eksik = [y for y in testler if not bul(y)]
    if eksik:
        return "Kanıttaki test ana dalda yok: %s. Testi yazdıysan PR aç." % ", ".join(eksik)
    if not any(bul(y) for y in digerleri):
        return "Kanıttaki uygulama dosyası ana dalda yok."
    for yol, islevler in adlar.items():
        metin = okuyucu(depo, bul(yol))
        yok = [a for a in islevler if not re.search(r"def %s\b" % re.escape(a), metin)]
        if yok:
            return "Kanıttaki test işlevi ana dalda yok: %s (%s)." % (", ".join(yok), yol)
    return None


def _pr_oku(gh, kimlik, url):
    def oku(*args):
        r = subprocess.run([gh, *args], capture_output=True, text=True, timeout=30, check=True)
        return json.loads(r.stdout)

    try:
        return oku("pr", "view", url, "--json",
                   "headRefName,baseRefName,files,state,isCrossRepository,headRefOid,labels,statusCheckRollup")
    except subprocess.CalledProcessError:
        pass
    depo = urun.depo(kimlik)
    yol = f"repos/{depo}/pulls/{url.split('/')[-1]}"
    ilk = oku("api", yol)
    dosyalar = oku("api", yol + "/files?per_page=100")
    son = oku("api", yol)
    for pr in (ilk, son):
        if (pr["html_url"] != url or pr["state"] != "open" or pr["draft"]
                or pr["user"]["login"] != "karacaismail" or pr["head"]["repo"]["full_name"] != depo
                or pr["changed_files"] != len(dosyalar)
                or any(pr[k][f] != ilk[k][f] for k in ("base", "head") for f in ("sha", "ref"))):
            raise ValueError("PR değişti veya eksik okundu.")
    return {"headRefName": son["head"]["ref"], "headRefOid": son["head"]["sha"],
            "baseRefName": son["base"]["ref"], "isCrossRepository": False, "state": "OPEN",
            "labels": son["labels"], "files": [{**d, "path": d["filename"]} for d in dosyalar]}


def urun_dogrula(kimlik, url):
    if not urun.pr_adresi(kimlik, url):
        return {"tur":"hata", "ayrinti":"Yanlış depo."}
    gh = _ayar("TQ_GH_BIN", os.path.join(EV, ".local/bin/gh"))
    try:
        pr = _pr_oku(gh, kimlik, url)
        not_ = None
        if not urun.urun_degisikligi(kimlik, pr):
            if not urun.yalniz_test(kimlik, pr):
                return {"tur":"hata", "ayrinti":"Ürün kodu, test veya doğru dal eksik: " + url}
            not_ = "Yalnız test eklendi. Davranış ana dalda vardı. PR incelemede doğrulanmalı."
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError):
        return {"tur":"hata", "ayrinti":"PR doğrulanamadı: " + url}
    # ProPR handles corecore and idpass PRs (propr label). It merges a PR by itself only with
    # the auto-merge label. The b3d ProPR merges by fast-forward and updates branches as
    # karacaismail (owner rule, 27 Kasım 2026), see metaops sunucu/propr. A fast-forward needs
    # a base branch that accepts it, so TQ_OTOMATIK_BIRLESTIRME lists the repositories.
    ek = {"not": not_} if not_ else {}
    depo = urun.depo(kimlik)
    otomatik = depo in [d.strip() for d in os.environ.get("TQ_OTOMATIK_BIRLESTIRME", "").split(",") if d.strip()]
    if pr.get("headRefOid"):
        ek["surum"] = pr["headRefOid"]
        ek["otomatik"] = otomatik
        if otomatik and "auto-merge" not in {l["name"] for l in pr.get("labels", [])}:
            ek["gec_etiket"] = any(
                c.get("name") == "build-and-test" and c.get("conclusion") == "SUCCESS"
                for c in pr.get("statusCheckRollup", []))
    try:
        subprocess.run([gh, "pr", "edit", url, "--add-label", "propr"] + (["--add-label", "auto-merge"] if otomatik else []),
                       capture_output=True, text=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        return {**ek, "tur":"pr", "ayrinti":url, "etiket":False, "not":" ".join(filter(None, [not_, "propr etiketi konamadı"]))}
    return dict({"tur":"pr", "ayrinti":url, "etiket":True}, **ek)


@activity.defn(name="ajan_calistir")
def ajan_calistir(gorev, hesap):
    return ajan_calistir_yerel(gorev, hesap)
