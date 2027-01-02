#!/bin/sh
# Builds ./bmap-tools from tools/: the gate, the test runner and the generator.
set -eu
cd "$(dirname "$0")/../tools"
blood pkg fetch
blood build --release -o ../bmap-tools
