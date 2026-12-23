#!/bin/sh
# Run everything that can run without root, without a VM and without network.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
cd "$ROOT"

echo "== python syntax"
python3 -m compileall -q apps base/tools tests

echo "== shell syntax"
for f in base/tools/*.sh base/live-build/config/hooks/normal/*.hook.chroot \
	base/live-build/config/hooks/live/*.hook.live tests/*.sh; do
	sh -n "$f"
done
sh -n base/live-build/auto/config

echo "== yaml"
python3 tests/check_yaml.py

echo "== unit tests"
python3 -m unittest discover -s tests -t . -v

echo "== labhub end to end"
python3 tests/labhub_e2e.py

echo "ALL LOCAL CHECKS PASSED"
