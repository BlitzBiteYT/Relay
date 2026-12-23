#!/bin/sh
# Start private Relay on the VM only. The phone connects through an SSH tunnel.
set -eu
cd "$(dirname "$0")"
umask 077
export RELAY_HOME="${RELAY_HOME:-/workspace/relay-data}"
PYTHON=.venv/bin/python
if [ ! -x "$PYTHON" ]; then PYTHON=python3; fi
case "${1:-start}" in
    mailpit)
        MAILPIT_BIN="${MAILPIT_BIN:-/workspace/relay-tools/mailpit}"
        if [ ! -x "$MAILPIT_BIN" ]; then MAILPIT_BIN=mailpit; fi
        exec "$MAILPIT_BIN" --listen 127.0.0.1:8025 --smtp 127.0.0.1:1025 ;;
    email) exec "$PYTHON" server.py email ;;
    start|setup|launch)
        if [ ! -f "$RELAY_HOME/private/relay.sqlite" ]; then
            "$PYTHON" server.py init
        fi
        if [ "${1:-start}" = "setup" ]; then
            "$PYTHON" server.py email
        fi
        if [ "${1:-start}" = "launch" ]; then
            "$PYTHON" server.py email --if-missing
            if ! curl -fsS --noproxy '*' --max-time 2 http://127.0.0.1:8025/api/v1/info >/dev/null 2>&1; then
                sh vm.sh mailpit &
                mailpid=$!
                trap 'kill "$mailpid" 2>/dev/null || true' EXIT
                sleep 1
                kill -0 "$mailpid"
                curl -fsS --noproxy '*' --max-time 2 http://127.0.0.1:8025/api/v1/info >/dev/null
            fi
            "$PYTHON" server.py serve --host 127.0.0.1 --port 3100
            exit
        fi
        exec "$PYTHON" server.py serve --host 127.0.0.1 --port 3100 ;;
    *) echo 'Usage: sh vm.sh [start|setup|launch|email|mailpit]' >&2; exit 2 ;;
esac
