# Upload the v2 test bundle and box scripts via the public SSH relay, then run
# the standalone test remotely. Deployment stays a separate explicit step.
set -e
$cfg = Join-Path $PSScriptRoot '..\deployments\public\ssh_config'
scp -F $cfg -r (Join-Path $PSScriptRoot '..\tools\v2test_bundle_20261214') 'rk3588-box:/home/sinz/v2test_bundle_20261214'
scp -F $cfg (Join-Path $PSScriptRoot 'box_v2_test_20261214.sh') (Join-Path $PSScriptRoot 'box_v2_deploy_20261214.sh') 'rk3588-box:/home/sinz/'
ssh -F $cfg rk3588-box 'chmod +x /home/sinz/box_v2_*.sh && /home/sinz/box_v2_test_20261214.sh'
