#!/usr/bin/env python3
"""Ev ve Belgeler klasörünün köküne yeni öğe açmayı durduran PreToolUse kancası.

Claude Code ve Codex aynı betiği kullanır. Olay JSON olarak standart girdiden gelir.
Kanca yalnız okur. Hiçbir dosya açmaz, silmez ya da taşımaz.

Engel yalnız iki kökte geçerlidir: ev klasörü ve onun Documents klasörü.
Alt klasöre yazma ve var olan dosyayı düzenleme serbesttir.

Kanca girdiyi anlayamazsa aracı durdurmaz. Bozuk bir kanca bütün ajanları durdurmasın.
Python 3.9 ile çalışır. Yalnız standart kitaplığı kullanır.
"""
import argparse
import json
import os
import pwd
import re
import shlex
import sys

PUNCT = "();<>|&\n"
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
PATCH_LINE = re.compile(r"^\*\*\* (?:Add File|Move to): (.+?)\s*$", re.M)


def ev_klasoru():
    deger = os.environ.get("KLASOR_KANCASI_EV")
    if deger:
        return os.path.realpath(deger)
    return os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)


class Denetim:
    def __init__(self, ev):
        self.ev = ev
        self.kokler = [ev, os.path.join(ev, "Documents")]

    def yol(self, ham, cwd):
        """Kabuktaki ~ ve $HOME açılır. Göreli yol cwd'ye bağlanır."""
        if ham == "~" or ham.startswith("~/"):
            ham = self.ev + ham[1:]
        for ad in ("${HOME}", "$HOME"):
            if ham == ad or ham.startswith(ad + "/"):
                ham = self.ev + ham[len(ad):]
        if "$" in ham or "`" in ham or not ham:
            return None
        if not os.path.isabs(ham):
            ham = os.path.join(cwd, ham)
        return os.path.normpath(ham)

    def yeni_kok_ogesi(self, hedef):
        """Hedef bir kökte yeni öğe açıyorsa o öğenin yolunu verir."""
        if hedef is None:
            return None
        ust = os.path.realpath(os.path.dirname(hedef))
        tam = os.path.join(ust, os.path.basename(hedef))
        for kok in self.kokler:
            if not tam.startswith(kok + os.sep):
                continue
            ilk = tam[len(kok) + 1:].split(os.sep, 1)[0]
            if not ilk:
                continue
            oge = os.path.join(kok, ilk)
            if not os.path.lexists(oge):
                return oge
        return None


def heredoc_govdesini_at(metin):
    """Heredoc gövdesi komut değildir. Gövdedeki > işareti yanlış alarm verir."""
    satirlar = metin.split("\n")
    cikti, bekle = [], []
    for satir in satirlar:
        if bekle:
            if satir.strip() == bekle[0]:
                bekle.pop(0)
            continue
        cikti.append(satir)
        bekle.extend(m.group(2) for m in HEREDOC.finditer(satir))
    return "\n".join(cikti)


def parcala(komut):
    lex = shlex.shlex(komut, posix=True, punctuation_chars=PUNCT)
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        return list(lex)
    except ValueError:
        return komut.split()


def ayirici_mi(tok):
    return tok and all(c in PUNCT for c in tok) and ">" not in tok and "<" not in tok


def bash_hedefleri(komut, cwd, denetim):
    """Komutun yazacağı yolları verir: yönlendirme, mkdir, touch, tee, cp, mv, ln."""
    hedefler = []
    tokenler = parcala(heredoc_govdesini_at(komut))
    komutlar, simdiki = [], []
    i = 0
    while i < len(tokenler):
        tok = tokenler[i]
        if ">" in tok and all(c in PUNCT for c in tok):
            hedef = tokenler[i + 1] if i + 1 < len(tokenler) else ""
            i += 2
            if tok.endswith("&") and (hedef.isdigit() or hedef == "-"):
                continue
            hedefler.append(denetim.yol(hedef, cwd))
            continue
        if "<" in tok and all(c in PUNCT for c in tok):
            i += 2
            continue
        if ayirici_mi(tok):
            if simdiki:
                komutlar.append(simdiki)
            simdiki = []
            i += 1
            continue
        simdiki.append(tok)
        i += 1
    if simdiki:
        komutlar.append(simdiki)

    for parca in komutlar:
        while parca and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", parca[0]):
            parca = parca[1:]
        while parca and parca[0] in ("sudo", "command", "exec", "nohup", "env"):
            parca = parca[1:]
        if not parca:
            continue
        ad = os.path.basename(parca[0])
        argumanlar = [a for a in parca[1:] if not a.startswith("-")]
        if ad == "cd":
            yeni = denetim.yol(argumanlar[0] if argumanlar else "~", cwd)
            if yeni:
                cwd = yeni
        elif ad in ("mkdir", "touch", "tee"):
            hedefler.extend(denetim.yol(a, cwd) for a in argumanlar)
        elif ad in ("cp", "mv", "ln", "install", "rsync") and len(argumanlar) >= 2:
            hedef = denetim.yol(argumanlar[-1], cwd)
            if hedef and os.path.isdir(hedef):
                for kaynak in argumanlar[:-1]:
                    hedefler.append(os.path.join(hedef, os.path.basename(kaynak.rstrip("/"))))
            else:
                hedefler.append(hedef)
    return hedefler


def metinler(deger):
    if isinstance(deger, str):
        yield deger
    elif isinstance(deger, dict):
        for v in deger.values():
            yield from metinler(v)
    elif isinstance(deger, list):
        for v in deger:
            yield from metinler(v)


def komut_metni(girdi):
    komut = girdi.get("command") if isinstance(girdi, dict) else None
    if isinstance(komut, list):
        if len(komut) >= 3 and komut[-2] in ("-c", "-lc"):
            return komut[-1]
        return shlex.join(str(k) for k in komut)
    return komut if isinstance(komut, str) else ""


def hedefleri_bul(olay, denetim):
    arac = olay.get("tool_name") or ""
    girdi = olay.get("tool_input") or {}
    cwd = olay.get("cwd") or os.getcwd()
    if arac in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        yol = girdi.get("file_path") or girdi.get("notebook_path") or ""
        return [denetim.yol(yol, cwd)]
    if arac in ("Bash", "shell", "local_shell", "exec_command"):
        return bash_hedefleri(komut_metni(girdi), cwd, denetim)
    if arac == "apply_patch":
        hedefler = []
        for metin in metinler(girdi):
            hedefler.extend(denetim.yol(m, cwd) for m in PATCH_LINE.findall(metin))
        return hedefler
    return []


def neden_yaz(ev, oge):
    dogru = os.path.join(ev, "Developer", "ajan-calisma", "<iş-numarası>")
    return (
        "Bu işlem durduruldu. "
        "Ajanlar ev klasörünün ve Belgeler klasörünün köküne yeni öğe açamaz. "
        "Açılmak istenen öğe şudur: %s. "
        "Dosyayı işin kendi klasörüne yazın: %s. "
        "Klasör adına kendi iş numaranızı yazın. "
        "Var olan dosyayı düzenlemek serbesttir."
        % (oge, dogru)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ajan", choices=("claude", "codex"), default="claude")
    parser.parse_args(argv)
    try:
        olay = json.loads(sys.stdin.read() or "{}")
        if not isinstance(olay, dict):
            return 0
        denetim = Denetim(ev_klasoru())
        for hedef in hedefleri_bul(olay, denetim):
            oge = denetim.yeni_kok_ogesi(hedef)
            if oge:
                cikti = {"hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": neden_yaz(denetim.ev, oge),
                }}
                sys.stdout.write(json.dumps(cikti, ensure_ascii=False) + "\n")
                return 0
    except Exception:  # noqa: BLE001 - bozuk girdi ajanı durdurmasın
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
