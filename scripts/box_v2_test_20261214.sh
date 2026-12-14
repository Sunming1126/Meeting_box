#!/bin/bash
# Standalone v2 pipeline test INSIDE the container; production files untouched.
set -euo pipefail
BUNDLE=/home/sinz/v2test_bundle_20261214
docker exec rk3588-meeting rm -rf /tmp/v2test /tmp/multi-agent-20261214
docker cp "$BUNDLE" rk3588-meeting:/tmp/v2test
docker exec rk3588-meeting python /tmp/v2test/run_test.py
docker cp rk3588-meeting:/tmp/multi-agent-20261214 "$BUNDLE-evidence"
echo "Evidence saved: $BUNDLE-evidence"
