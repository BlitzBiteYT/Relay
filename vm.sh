#!/bin/sh
# Start private Relay on the VM only. The phone connects through an SSH tunnel.
set -eu
cd "$(dirname "$0")"
umask 077
export RELAY_HOME="${RELAY_HOME:-/workspace/relay-data}"
PYTHON=/opt/codex/runtimes/codex-primary-runtime/dependencies/python/bin/python3
if [ ! -x "$PYTHON" ]; then PYTHON=python3; fi
case "${1:-start}" in
    email) exec "$PYTHON" server.py email ;;
    start|setup)
        if [ ! -f "$RELAY_HOME/private/relay.sqlite" ]; then
            "$PYTHON" server.py init
        fi
        if [ "${1:-start}" = "setup" ]; then
            "$PYTHON" server.py email
        fi
        exec "$PYTHON" server.py serve --host 127.0.0.1 --port 3100 ;;
    *) echo 'Usage: sh vm.sh [start|setup|email]' >&2; exit 2 ;;
esac
