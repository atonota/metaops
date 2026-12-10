#!/bin/sh
# Keep one Paperclip server in the foreground for a supervisor.
#
# The supervisor (launchd on macOS, systemd or Docker on Linux) restarts this
# script whenever the server exits. Paperclip exits on purpose when it loses its
# controller lease, for example after the machine wakes from sleep.
#
# Settings come from the environment or from the file named in
# PAPERCLIP_ENV_FILE. Nothing here is specific to one machine.
#
#   PAPERCLIP_VERSION       required, the exact paperclipai version to run
#   PAPERCLIP_PORT          port the server listens on (default 3100)
#   PAPERCLIP_HOST          host the server listens on (default 127.0.0.1)
#   PAPERCLIP_NPX           npx executable (default npx)
#   PAPERCLIP_WORKDIR       working directory of the server (default $HOME)
#   PAPERCLIP_WAIT_SECONDS  pause between port checks (default 10)
#   PAPERCLIP_MAX_FILES     open file limit to request (default 65536)
#   PAPERCLIP_RECOVER_SCRIPT  script that cancels run records whose process is
#                           gone (default olu_calisma_kapat.cjs next to this
#                           script, else ../orkestrator/); empty disables it
#   PAPERCLIP_RECOVER_TRIES health checks before recovery gives up (default 60)
#   PAPERCLIP_NODE          node executable (default node)
set -eu

# The server passes its environment on to every agent it starts. Variables of a
# Claude Code session must not reach the agents: they describe another session.
for name in $(env | sed -n 's/^\(CLAUDECODE\)=.*/\1/p; s/^\(CLAUDE_CODE_[A-Za-z0-9_]*\)=.*/\1/p'); do
    unset "$name"
done

if [ -n "${PAPERCLIP_ENV_FILE:-}" ] && [ -f "$PAPERCLIP_ENV_FILE" ]; then
    set -a
    # shellcheck disable=SC1090
    . "$PAPERCLIP_ENV_FILE"
    set +a
fi

if [ -z "${PAPERCLIP_VERSION:-}" ]; then
    echo "run.sh: PAPERCLIP_VERSION is not set" >&2
    exit 64
fi

PORT="${PAPERCLIP_PORT:-3100}"
HOST="${PAPERCLIP_HOST:-127.0.0.1}"
NPX="${PAPERCLIP_NPX:-npx}"
WAIT="${PAPERCLIP_WAIT_SECONDS:-10}"

# True while any process answers on the port. curl exits 7 when the connection
# is refused, which is the only state where starting a server is safe.
port_in_use() {
    curl -s -o /dev/null --max-time 3 "http://$HOST:$PORT/api/health"
    [ "$?" -ne 7 ]
}

set +e
while port_in_use; do
    sleep "$WAIT"
done
set -e

# Rule L-1: once the new server answers, cancel run records that still look
# "running" although their process is gone, so their work returns to the queue.
# The decision is only whether the process exists; there is no age limit.
# Recovery runs in the background and never stops the server from starting.
HERE=$(cd "$(dirname "$0")" && pwd)
if [ -z "${PAPERCLIP_RECOVER_SCRIPT+set}" ]; then
    PAPERCLIP_RECOVER_SCRIPT="$HERE/olu_calisma_kapat.cjs"
    [ -f "$PAPERCLIP_RECOVER_SCRIPT" ] || PAPERCLIP_RECOVER_SCRIPT="$HERE/../orkestrator/olu_calisma_kapat.cjs"
fi

# Rule L-2: recover agents stuck in the "pausing" state. A quota-cancelled run
# makes the pause host step wait forever, so the agent never finishes pausing
# and burns attempts each tick. There is no API transition out of pausing, so
# the script resets the lifecycle row directly. Empty disables it.
if [ -z "${PAPERCLIP_PAUSING_SCRIPT+set}" ]; then
    PAPERCLIP_PAUSING_SCRIPT="$HERE/pausing_kurtar.cjs"
    [ -f "$PAPERCLIP_PAUSING_SCRIPT" ] || PAPERCLIP_PAUSING_SCRIPT="$HERE/../orkestrator/pausing_kurtar.cjs"
fi

recover_dead_runs() {
    # Only runs started before this server are candidates. A run the new server
    # starts can end before its record is updated; it must not be cancelled.
    boot=$(date +%s)
    tries=0
    until curl -sf -o /dev/null --max-time 3 "http://$HOST:$PORT/api/health"; do
        tries=$((tries + 1))
        if [ "$tries" -ge "${PAPERCLIP_RECOVER_TRIES:-60}" ]; then
            echo "run.sh: recovery skipped, the server did not answer" >&2
            return 0
        fi
        sleep "$WAIT"
    done
    if [ -n "$PAPERCLIP_RECOVER_SCRIPT" ]; then
        if PAPERCLIP_API="http://$HOST:$PORT/api" OLU_CALISMA_MIN_SANIYE=0 OLU_CALISMA_ONCESI="$boot" \
            "${PAPERCLIP_NODE:-node}" "$PAPERCLIP_RECOVER_SCRIPT" --apply >&2; then
            echo "run.sh: recovery done" >&2
        else
            echo "run.sh: recovery failed, the server keeps running" >&2
        fi
    fi
    # Rule L-2: recover agents stuck in "pausing" by resetting their lifecycle
    # row in the database. A failure never stops the server.
    if [ -n "$PAPERCLIP_PAUSING_SCRIPT" ]; then
        if "${PAPERCLIP_NODE:-node}" "$PAPERCLIP_PAUSING_SCRIPT" --apply >&2; then
            echo "run.sh: pausing recovery done" >&2
        else
            echo "run.sh: pausing recovery failed, the server keeps running" >&2
        fi
    fi
}

if [ -n "$PAPERCLIP_RECOVER_SCRIPT" ] || [ -n "$PAPERCLIP_PAUSING_SCRIPT" ]; then
    (set +e; recover_dead_runs) </dev/null &
fi

cd "${PAPERCLIP_WORKDIR:-$HOME}"
ulimit -n "${PAPERCLIP_MAX_FILES:-65536}" 2>/dev/null || true
export PAPERCLIP_PORT="$PORT"
exec "$NPX" -y --prefer-offline "paperclipai@$PAPERCLIP_VERSION" run
