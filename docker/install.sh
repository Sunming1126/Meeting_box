#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[ "$(uname -m)" = aarch64 ] || { echo 'Requires ARM64 RK3588 Linux'; exit 1; }
[ -d /dev/dri ] || { echo 'NPU/DRM driver is missing'; exit 1; }
command -v docker >/dev/null || { echo 'Install Docker Engine first'; exit 1; }
ROOT="${RK_MEETING_ROOT:-/opt/rk3588-meeting}"
mkdir -p "$ROOT/models/llm" "$ROOT/models/asr" "$ROOT/data" "$ROOT/secrets"
if [ -f SHA256SUMS ]; then sha256sum -c SHA256SUMS; fi
if [ -f rk3588-meeting-image.tar.gz ]; then gzip -dc rk3588-meeting-image.tar.gz | docker load; fi
if [ -f rk3588-meeting-models.tar ]; then tar -xf rk3588-meeting-models.tar -C "$ROOT/models"; fi
if [ ! -s "$ROOT/secrets/api_key" ]; then
 umask 077
 printf 'sk-rk3588-' > "$ROOT/secrets/api_key"
 od -An -N32 -tx1 /dev/urandom | tr -d ' \n' >> "$ROOT/secrets/api_key"
 printf '\n' >> "$ROOT/secrets/api_key"
fi
[ -f "$ROOT/models/llm/qwen3.5-2b_w8a8_rk3588.rkllm" ] || { echo 'Missing LLM model'; exit 1; }
docker image inspect rk3588-meeting:1.0 >/dev/null
if docker container inspect rk3588-meeting >/dev/null 2>&1; then
 echo 'Container already exists. Stop/remove it deliberately before reinstalling; data is preserved.'; exit 1
fi
docker run -d --name rk3588-meeting --restart unless-stopped --network host  --device /dev/dri:/dev/dri --security-opt no-new-privileges:true  --log-opt max-size=10m --log-opt max-file=3  -e PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-}"  -v "$ROOT/models/llm:/app/llm/models:ro"  -v "$ROOT/models/asr:/app/meeting/models:ro"  -v "$ROOT/data:/app/meeting/data"  -v "$ROOT/secrets/api_key:/run/secrets/api_key:ro" rk3588-meeting:1.0
systemctl enable docker
echo "API: http://<box-ip>:8100/v1; key file: $ROOT/secrets/api_key"
echo 'Web: local loopback port 8090. Set up an authenticated HTTPS proxy for remote microphone use.'
