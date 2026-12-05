#!/bin/sh
# FLOKTRON · automatic runs on Linux (cron).   sh scripts/install/install_linux.sh on | off
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"; PY=$(command -v python3) || { echo "python3 not found"; exit 1; }
"$PY" scripts/install/deps_ok.py requirements-lock.txt >/dev/null || "$PY" -m pip install --user -q --require-hashes -r requirements-lock.txt
# 0.64: no temporary file in the shared /tmp — the new table goes to crontab through a pipe
NEW=$(crontab -l 2>/dev/null | awk -v r="$ROOT" 'index($0, r)==0'; [ "$1" = "on" ] && FLOKTRON_ASK_TRIAL=1 "$PY" scripts/install/schedule.py linux "$ROOT" "$PY")
printf '%s\n' "$NEW" | crontab - || { echo "crontab could not be written"; exit 1; }
[ "$1" = "on" ] && echo "FLOKTRON automatic runs ON (crontab -l to see)" || echo "FLOKTRON automatic runs OFF"
