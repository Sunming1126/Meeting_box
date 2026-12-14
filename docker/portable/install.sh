#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
IMAGE=rk3588-meeting:1.1
NAME=rk3588-meeting
ROOT="${RK_MEETING_ROOT:-/opt/rk3588-meeting}"
[ "$EUID" -eq 0 ] || { echo 'Run: sudo bash install.sh'; exit 1; }
[ "$(uname -m)" = aarch64 ] || { echo 'Requires RK3588 ARM64 Linux (not Android or x86)'; exit 1; }
command -v docker >/dev/null || { echo 'Install Docker Engine first; see configuration guide.'; exit 1; }
for tool in ss realpath sha256sum tar gzip df systemctl; do command -v "$tool" >/dev/null || { echo "Missing host command: $tool"; exit 1; }; done
docker info >/dev/null
[ -d /dev/dri ] || { echo 'Missing host NPU/DRM driver: /dev/dri'; exit 1; }
ROOT="$(realpath -m "$ROOT")"
case "$ROOT" in /|/opt|/home|/usr|/var|/etc) echo 'Choose a dedicated installation directory'; exit 1;; esac
if docker container inspect "$NAME" >/dev/null 2>&1; then
 echo 'Container rk3588-meeting already exists. Installation refused to preserve its data.'
 echo 'See guide for a deliberate upgrade; do not run two copies of the NPU model.'; exit 1
fi
for port in 8080 8090 8091 8100; do
 if ss -lntH | awk '{print $4}' | grep -Eq ":${port}$"; then
  echo "Port $port is already in use. Stop the old meeting/model/mobile service first."; exit 1
 fi
done
[ -f SHA256SUMS ] || { echo 'Missing checksum manifest'; exit 1; }
sha256sum -c SHA256SUMS
mkdir -p "$ROOT"
FREE_KB=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
[ "$FREE_KB" -ge 2097152 ] || { echo 'At least 2 GiB additional free space is required after downloading models.'; exit 1; }
mkdir -p "$ROOT/models" "$ROOT/data" "$ROOT/secrets"
if ! RK_MEETING_ROOT="$ROOT" bash ./download-models.sh --check-only; then
 echo 'Models are not included in this package. Run: sudo bash download-models.sh'; exit 1
fi
gzip -dc rk3588-meeting-image.tar.gz | docker load
for file in llm/qwen3.5-2b_w8a8_rk3588.rkllm asr/silero_vad.onnx asr/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17/model.int8.onnx; do
 [ -f "$ROOT/models/$file" ] || { echo "Missing model: $file"; exit 1; }
done
if [ ! -s "$ROOT/secrets/api_key" ]; then
 (umask 077; printf 'sk-rk3588-' > "$ROOT/secrets/api_key"; od -An -N32 -tx1 /dev/urandom | tr -d ' \n' >> "$ROOT/secrets/api_key"; printf '\n' >> "$ROOT/secrets/api_key")
fi
docker run -d --name "$NAME" --restart unless-stopped --network host \
 --device /dev/dri:/dev/dri --security-opt no-new-privileges:true \
 --log-opt max-size=10m --log-opt max-file=3 \
 -v "$ROOT/models/llm:/app/llm/models:ro" \
 -v "$ROOT/models/asr:/app/meeting/models:ro" \
 -v "$ROOT/data:/app/meeting/data" \
 -v "$ROOT/secrets/api_key:/run/secrets/api_key:ro" "$IMAGE"
systemctl enable docker
echo 'Waiting for local ASR and NPU model (up to 180 seconds)...'
for attempt in $(seq 1 90); do
 state=$(docker inspect -f '{{.State.Health.Status}}' "$NAME")
 if [ "$state" = healthy ]; then
  echo 'READY. Next: sudo bash configure-hotspot.sh (run from local console or USB).'
  echo "Data: $ROOT/data; Mobile API: http://<box-ip>:8091"
  exit 0
 fi
 sleep 2
done
echo 'Startup is not yet healthy. Inspect: docker logs --tail 100 rk3588-meeting'
exit 1
