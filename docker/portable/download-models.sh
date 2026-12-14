#!/bin/bash
set -euo pipefail
HERE="$(dirname "$(readlink -f "$0")")"
ROOT="$(realpath -m "${RK_MEETING_ROOT:-/opt/rk3588-meeting}")"
case "$ROOT" in /|/opt|/home|/usr|/var|/etc) echo 'Choose a dedicated installation directory'; exit 1;; esac
verify() { (cd "$ROOT/models" && sha256sum -c "$HERE/MODEL_SHA256SUMS"); }
if [ "${1:-}" = --check-only ]; then verify; exit 0; fi
[ "$EUID" -eq 0 ] || { echo 'Run: sudo bash download-models.sh'; exit 1; }
command -v curl >/dev/null || { echo 'Install curl first'; exit 1; }
mkdir -p "$ROOT/models/llm" "$ROOT/models/asr/mobile" "$ROOT/downloads"
fetch() {
 local url="$1" destination="$2" checksum="$3"
 if [ -f "$destination" ] && printf '%s  %s\n' "$checksum" "$destination" | sha256sum -c - >/dev/null 2>&1; then
  echo "Already verified: $(basename "$destination")"; return
 fi
 curl --fail --location --retry 5 --continue-at - --output "$destination.part" "$url"
 printf '%s  %s\n' "$checksum" "$destination.part" | sha256sum -c -
 mv -- "$destination.part" "$destination"
}
fetch 'https://huggingface.co/t-firefly/qwen3.5-2b-rkllm-rk3588/resolve/5d549dda8fb76e35b0b07ae243ef932b20b81708/qwen3.5-2b_w8a8_rk3588.rkllm' \
 "$ROOT/models/llm/qwen3.5-2b_w8a8_rk3588.rkllm" db51bb3bf432441c9efa21c34d5431a8b32c8d7eea59d28d5ebeef71c65b18ff
fetch 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx' \
 "$ROOT/models/asr/silero_vad.onnx" 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6
ASR=sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17
if ! (cd "$ROOT/models" && grep '  asr/sherpa-' "$HERE/MODEL_SHA256SUMS" | sha256sum -c - >/dev/null 2>&1); then
 fetch "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$ASR.tar.bz2" \
  "$ROOT/downloads/sensevoice-int8.tar.bz2" 7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e
 tar --no-same-owner -xjf "$ROOT/downloads/sensevoice-int8.tar.bz2" -C "$ROOT/models/asr"
fi
fetch 'https://huggingface.co/csukuangfj/vad/resolve/main/silero_vad.onnx' \
 "$ROOT/models/asr/mobile/silero_vad.onnx" a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28
verify
echo 'Models verified. Continue with: sudo bash install.sh'
