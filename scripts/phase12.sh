#!/bin/bash
# Phase 12's tranche runner (scripts/phase12.py) under a trap (P12-A_01b, S6).
#
#   scripts/phase12.sh freeze | run N | status | test-push
#
# If `run` ends without having sent a message (the runner was killed, or died), the EXIT trap runs
# `phase12 after-exit`, which stops any run it left behind and sends "stopped". No secret is ever on
# a command line: the runner reads NTFY_TOPIC and NTFY_TOKEN from .env itself.
set -u
cd "$(dirname "$0")/.." || exit 2
PY="${PYTHON:-python3}"
PHASE12_INVOCATION="$(date -u +%Y%m%dT%H%M%SZ)-$$"
export PHASE12_INVOCATION
command="${1:-}"
status=0
after() {
  if [ "$command" = "run" ]; then
    "$PY" -m scripts.phase12 after-exit "$status"
  fi
}
trap after EXIT
trap 'exit 143' TERM HUP
trap 'true' INT  # Ctrl-C is the runner's: once, it stops after the current run; twice, it kills it
"$PY" -m scripts.phase12 "$@"
status=$?
exit "$status"
