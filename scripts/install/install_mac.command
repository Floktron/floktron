#!/bin/zsh
# FLOKTRON · switch on automatic runs on a Mac (double-click). Switch off: run again and answer "off".
# Times come from config/config.yaml → schedule. The Mac must be on (sleep is OK if "wake" is set in Energy settings).
cd "$(dirname "$0")/../.." || exit 1
ROOT="$PWD"; LA="$HOME/Library/LaunchAgents"; U=$(id -u)
PY=$(command -v python3); [[ -z "$PY" ]] && { echo "python3 not found — install it from python.org"; read; exit 1; }
"$PY" scripts/install/deps_ok.py requirements-lock.txt >/dev/null || "$PY" -m pip install --user -q --require-hashes -r requirements-lock.txt
ID=$("$PY" -c "import hashlib,sys;print(hashlib.md5(sys.argv[1].encode()).hexdigest()[:6])" "$ROOT")
for f in "$LA"/floktron.$ID.*.plist(N); do launchctl bootout gui/$U "$f" 2>/dev/null; rm -f "$f"; done
echo "FLOKTRON in: $ROOT"
echo -n "Type 'on' to switch automatic runs on, 'off' to switch them off: "; read ans
[[ "$ans" != "on" ]] && { echo "FLOKTRON automatic runs are OFF."; read -k 1; exit 0; }
mkdir -p "$LA"
FLOKTRON_ASK_TRIAL=1 "$PY" "$ROOT/scripts/install/schedule.py" mac "$ROOT" "$PY" "$ID" "$LA" || { read; exit 1; }
for f in "$LA"/floktron.$ID.*.plist(N); do launchctl bootstrap gui/$U "$f" && echo "on: $(basename $f .plist)"; done
# 0.99.51: one background run at once — does macOS let it work from this folder?
echo; echo "Checking one background run (up to 40 s)…"; T0=$(date +%s)
launchctl kickstart gui/$U/floktron.$ID.collect 2>/dev/null
for i in {1..8}; do sleep 5; "$PY" "$ROOT/scripts/install/schedule.py" probe "$ROOT" "$T0" >/dev/null; r=$?; [[ $r -ne 5 ]] && break; done
"$PY" "$ROOT/scripts/install/schedule.py" probe "$ROOT" "$T0"
echo; echo "Done. Log: $ROOT/data/run.log  ·  Mac must stay on. Press any key."; read -k 1
