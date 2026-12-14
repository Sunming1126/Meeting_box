#!/bin/bash
set -euo pipefail
DEST=/home/sinz/meeting-docker/portable-export-20261127
mkdir -p "$DEST"
docker save rk3588-meeting:1.1 | gzip -1 > "$DEST/rk3588-meeting-image.tar.gz"
sha256sum "$DEST/rk3588-meeting-image.tar.gz"
