set -eu
mkdir -p /home/sinz/meeting-docker/release
cd /home/sinz/meeting-docker/release
docker save rk3588-meeting:1.0 | gzip -1 > rk3588-meeting-image.tar.gz
tar -cf rk3588-meeting-models.tar --transform='s,^models/,llm/,' -C /home/sinz/rkllm-qwen35 models
# Add the ASR models under a distinct name.
tar -rf rk3588-meeting-models.tar --transform='s,^models/,asr/,' -C /home/sinz/meeting-app models
sha256sum rk3588-meeting-image.tar.gz rk3588-meeting-models.tar > SHA256SUMS
ls -lh
