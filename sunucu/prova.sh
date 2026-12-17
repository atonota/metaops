#!/bin/sh
# Rehearsal of kur.py with real containers. CI runs it on every pull request.
# 1. Installs the checked out commit and reads its health answer.
# 2. Builds a deliberately broken copy of the service from a temporary folder,
#    installs it under the version name "prova-bozuk" and expects the return
#    to the good commit.
# The rehearsal creates no commit and changes no tracked file.
# Usage: sh sunucu/prova.sh   (run from the repository root)
set -eu

ENV_FILE=sunucu/sunucu.env.example
served() {
  curl -fsS -m 5 http://127.0.0.1:8790/health \
    | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["surum"])'
}

good=$(git rev-parse HEAD)
broken=$(mktemp -d)
cleanup() {
  docker compose -p mo-sunucu down --volumes >/dev/null 2>&1 || true
  rm -rf "$broken" sunucu/.kurulu-surum
}
trap cleanup EXIT

rm -f sunucu/.kurulu-surum
python3 -I sunucu/kur.py --env-file "$ENV_FILE"
[ "$(served)" = "$good" ] || { echo "PROVA KALDI: iyi sürüm yanıt vermiyor"; exit 1; }

cp -R sunucu/kontrol/. "$broken"
sed -i.bak 's/good = state == "SUCCESS"/good = False/' "$broken/kontrol/uygulama.py"
grep -q "good = False" "$broken/kontrol/uygulama.py" || { echo "PROVA KALDI: bozuk kopya üretilemedi"; exit 1; }

code=0
KONTROL_KAYNAK="$broken" python3 -I sunucu/kur.py --env-file "$ENV_FILE" --version prova-bozuk || code=$?
[ "$code" = 1 ] || { echo "PROVA KALDI: bozuk sürümde çıkış kodu $code, beklenen 1"; exit 1; }
[ "$(served)" = "$good" ] || { echo "PROVA KALDI: önceki sürüme dönülmedi"; exit 1; }
echo "PROVA GEÇTİ: kurulum ve geri dönüş çalışıyor"
