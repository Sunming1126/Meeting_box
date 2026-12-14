set -eu
systemctl stop rk3588-meeting rk3588-qwen35
if ! docker run -d --name rk3588-meeting --restart unless-stopped --network host --device /dev/dri:/dev/dri --security-opt no-new-privileges:true --log-opt max-size=10m --log-opt max-file=3 -e PUBLIC_ORIGIN=https://47.104.9.105 -v /home/sinz/rkllm-qwen35/models:/app/llm/models:ro -v /home/sinz/meeting-app/models:/app/meeting/models:ro -v /home/sinz/meeting-app/data:/app/meeting/data -v /home/sinz/meeting-docker/api_key:/run/secrets/api_key:ro rk3588-meeting:1.0; then
 systemctl start rk3588-meeting rk3588-qwen35
 exit 1
fi
