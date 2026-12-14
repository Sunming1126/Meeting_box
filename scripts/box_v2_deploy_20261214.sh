#!/bin/bash
# Deploy the v2 summary pipeline. The frozen-transcript test MUST pass first;
# otherwise this script aborts and the formal service keeps running v1.
set -euo pipefail
BUNDLE=/home/sinz/v2test_bundle_20261214
docker exec rk3588-meeting rm -rf /tmp/v2test /tmp/multi-agent-20261214
docker cp "$BUNDLE" rk3588-meeting:/tmp/v2test
docker exec rk3588-meeting python /tmp/v2test/run_test.py | tee "$BUNDLE-deploy-test.log"
grep -q "OVERALL PASS" "$BUNDLE-deploy-test.log" || { echo 'Test failed; deployment aborted. Formal service untouched.'; exit 1; }

docker rm -f rk3588-meeting
docker run -d --name rk3588-meeting --restart unless-stopped --network host \
  --device /dev/dri:/dev/dri --security-opt no-new-privileges:true \
  --log-opt max-size=10m --log-opt max-file=3 \
  -e PUBLIC_ORIGIN=https://47.104.9.105 -e MEETING_SUMMARY_PIPELINE=v2 \
  -v /home/sinz/rkllm-qwen35/models:/app/llm/models:ro \
  -v /home/sinz/meeting-app/models:/app/meeting/models:ro \
  -v /home/sinz/meeting-app/data:/app/meeting/data \
  -v /home/sinz/meeting-docker/api_key:/run/secrets/api_key:ro \
  rk3588-meeting:1.0
sleep 3

docker exec rk3588-meeting mkdir -p /app/meeting_v2/summaries/multi_agent
docker cp "$BUNDLE/meeting_v2/__init__.py" rk3588-meeting:/app/meeting_v2/__init__.py
docker cp "$BUNDLE/meeting_v2/domain/contracts.py" rk3588-meeting:/app/meeting_v2/domain/contracts.py
docker cp "$BUNDLE/meeting_v2/summaries/worker.py" rk3588-meeting:/app/meeting_v2/summaries/worker.py
docker cp "$BUNDLE/meeting_v2/summaries/fact_extractor.py" rk3588-meeting:/app/meeting_v2/summaries/fact_extractor.py
docker cp "$BUNDLE/meeting_v2/summaries/multi_agent/__init__.py" rk3588-meeting:/app/meeting_v2/summaries/multi_agent/__init__.py
docker cp "$BUNDLE/meeting_v2/summaries/multi_agent/pipeline.py" rk3588-meeting:/app/meeting_v2/summaries/multi_agent/pipeline.py
docker restart rk3588-meeting
sleep 5

docker exec -w /app rk3588-meeting python -c "import os; print('pipeline-flag', os.environ.get('MEETING_SUMMARY_PIPELINE')); from meeting_v2.summaries.multi_agent.pipeline import run; print('v2-import-ok')"
curl -fsS http://127.0.0.1:8091/health || curl -fsS http://127.0.0.1:8091/api/health
echo
echo 'DEPLOYED: rk3588-meeting now runs MEETING_SUMMARY_PIPELINE=v2 with the tested pipeline files.'
