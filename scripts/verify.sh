#!/bin/sh
# Everything to run before a push, stopping at the first failure.
set -eu
cd "$(dirname "$0")/.."
blood check
blood lint
blood test
python3 scripts/check.py
blood build -o bmap-dev
if [ "$(uname -s)" = Linux ] && [ "$(id -u)" = 0 ]; then
    scripts/lab.sh python3 scripts/run_cases.py ./bmap-dev
else
    python3 scripts/run_cases.py ./bmap-dev
fi
echo "verified"
