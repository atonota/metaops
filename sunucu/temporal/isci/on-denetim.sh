#!/usr/bin/env bash
# on-denetim.sh "<PR title>": runs the short CI checks of the current repository before a push.
# It skips a check when the repository does not have it. It exits with 1 when a check fails.
# Gitleaks and ShellCheck need containers, so only CI runs them.
set -uo pipefail
title="${1:?Usage: on-denetim.sh \"<PR title>\"}"
cd "$(git rev-parse --show-toplevel)" || exit 2
git fetch -q origin main || exit 2
changes=$(git diff --numstat origin/main...HEAD) || exit 2
lines=$(awk '{n += $1 + $2} END {print n+0}' <<< "$changes")
if (( lines > 250 )); then
    echo "PR $lines satırı değiştiriyor. Hedef 250 satır. İşi bölün veya aşımın nedenini açıklayın." >&2
fi
base="$(git merge-base origin/main HEAD)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
tools="${ON_DENETIM_TOOLS:-/tmp/on-denetim-$(id -u)}"
export UV_PYTHON_INSTALL_DIR="$tools/python" UV_CACHE_DIR="$tools/uv" PR_TITLE="$title"

files=()
requirements=()
for file in dev/requirements-deploy-tests.txt dev/requirements-contract-tests.txt; do
    [[ -f "$file" ]] && files+=("$file") && requirements+=(-r "$file")
done
if ((${#files[@]})); then
    # Each requirement set gets its own environment, so parallel agents do not share a changing one.
    key="$(cat "${files[@]}" | sha256sum | cut -c1-16)"
    env_dir="$tools/env-$key"
    if [[ ! -f "$env_dir/ready" ]]; then
        mkdir -p "$tools"
        uv venv -q --clear --python 3.14 "$env_dir.$$" &&
            uv pip install -q --python "$env_dir.$$/bin/python" "${requirements[@]}" || exit 2
        touch "$env_dir.$$/ready"
        mv -T "$env_dir.$$" "$env_dir" 2>/dev/null || rm -rf -- "$env_dir.$$"
    fi
    export PATH="$env_dir/bin:$PATH"
fi

check() {
    local name="$1" code=0
    shift
    timeout 600 "$@" >"$work/$name.log" 2>&1 || code=$?
    if ((code)); then
        cp "$work/$name.log" "/tmp/on-denetim-$name.log"
        echo "DUSTU $name (kod $code). Kayit: /tmp/on-denetim-$name.log"
        touch "$work/failed"
    else
        echo "gecti $name"
    fi
}

deploy_file() {
    local code=0
    python -B -I -m unittest discover -s deploy/tests -p "$1" >"$2/$1.log" 2>&1 || code=$?
    # Exit status 5 means that the file has no tests.
    ((code == 0 || code == 5)) || { cat "$2/$1.log"; return 1; }
}
deploy_tests() {
    mkdir "$work/deploy"
    find deploy/tests -maxdepth 1 -name 'test_*.py' -printf '%f\0' |
        xargs -0 -P 8 -I{} bash -c 'deploy_file "$1" "$2"' _ {} "$work/deploy"
}
rule_scan() {
    # Semgrep writes its settings under HOME. The agent's own HOME is read-only.
    local before code=0
    export HOME="$work/home" SEMGREP_ENABLE_VERSION_CHECK=0
    mkdir "$HOME"
    before="$(uv run -q --no-project --python 3.12 python -B dev/security/semgrep_exceptions.py --snapshot)" || return 1
    uvx -q --python 3.12 --exclude-newer "$TOOL_CUTOFF" "semgrep@$SEMGREP_VERSION" scan --error --strict \
        --metrics=off --json --timeout 20 --config dev/security/fixtures --exclude 'dev/security/fixtures/' . \
        >"$work/scan.json" || code=$?
    uv run -q --no-project --python 3.12 python -B dev/security/semgrep_exceptions.py "$work/scan.json" "$code" "$before"
}
export -f deploy_file deploy_tests rule_scan
export work

[[ -f dev/name_guard/check_pr_text.py ]] &&
    check ad python -I dev/name_guard/check_pr_text.py --title-env PR_TITLE --base "$base" --head HEAD &
[[ -f dev/naming/check_new_names.py ]] &&
    check adlandirma python -B dev/naming/check_new_names.py --base-ref "$base" &
[[ -f dev/comment_language/check_comments.py ]] &&
    check yorum python -I dev/comment_language/check_comments.py --check --base-ref origin/main &
[[ -x dev/bin/ai-readiness ]] && check hazirlik dev/bin/ai-readiness &
[[ -d deploy/tests ]] && check dagitim bash -c deploy_tests &
if [[ -f dev/security/tool-versions.env ]]; then
    set -a
    source dev/security/tool-versions.env
    set +a
    check bandit uv run -q --no-project --python 3.12 python -B dev/security/scans.py bandit &
    check tarama bash -c rule_scan &
fi
wait
if [[ -e "$work/failed" ]]; then
    echo "Gondermeyin. Dusen denetimlerin hepsini tek gondermede duzeltin."
    exit 1
fi
echo "Kisa denetimler gecti."
