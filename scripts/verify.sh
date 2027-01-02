#!/bin/sh
# Everything to run before a push, stopping at the first failure.
set -eu
cd "$(dirname "$0")/.."
scripts/build-tools.sh
(cd tools && blood check && blood lint && blood test)
blood check
blood lint
blood test
./bmap-tools check
blood build -o bmap-dev
./bmap-tools cases ./bmap-dev
echo "verified"
