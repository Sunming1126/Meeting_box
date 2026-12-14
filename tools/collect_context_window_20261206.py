"""Collect synthetic-only artifacts and retain both strict and whitespace-neutral date scoring."""
import json
import re
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ADB=['adb','-s','1f25a7cf58fbe098']
reports=[]
for name in ['context-window-20261206','context-meeting-20261206']:
    remote='/home/sinz/'+name;local=ROOT/'tests/models'/name;local.mkdir(parents=True,exist_ok=True)
    paths=subprocess.check_output(ADB+['shell',f"find {remote} -maxdepth 2 -type f \\( -name '*.json' -o -name '*.log' -o -name 'server-*.py' -o -name 'run.py' \\)"],text=True).splitlines()
    for path in paths:
        path=path.strip()
        if not path.startswith(remote+'/') or '/data/' in path:continue
        destination=local/Path(path).relative_to(remote);destination.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(ADB+['pull',path,str(destination)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    data=json.loads((local/'results.json').read_text(encoding='utf-8'));reports.append(data)
    for level in data['levels']:
        for record in level.get('requests',[]):
            if not record['label'].startswith('near-full'):continue
            answer=record.get('parsed',{})
            matches=dict(code=answer.get('code')=='MANGO72',budget=str(answer.get('budget','')).strip() in ('7319','7319元'),owner=answer.get('owner')=='沈岚',due=re.sub(r'\s+','',str(answer.get('due','')))=='12月18日')
            record['dateWhitespaceNeutralMatches']=matches
            record['dateWhitespaceNeutralScore']=sum(matches.values())
    (local/'analysis.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
summary=[]
for campaign in reports:
    for level in campaign['levels']:
        for record in level.get('requests',[]):
            if not record['label'].startswith('near-full'):continue
            response=record.get('response',{});metrics=response.get('metrics',{})
            summary.append(dict(configuredContext=level['configuredContext'],kind=record['label'],inputTokens=record.get('actualPromptTokens'),outputTokens=response.get('usage',{}).get('completion_tokens'),expectedInputMatches=record.get('inputCountMatches'),totalSeconds=record['elapsedSeconds'],prefillSeconds=metrics.get('prefill_ms',0)/1000,firstTokenSeconds=metrics.get('first_token_s'),generationTokensPerSecond=metrics.get('tokens_per_second'),maxObservedRssMiB=record['maximumObservedRssMiB'],minAvailableMiB=record['minimumAvailableMiB'],swapGrowthMiB=(record['maximumSwapUsedMiB']-record['initialMemory']['swapUsedKiB']/1024),strictScore=record.get('retrievalScore'),dateWhitespaceNeutralScore=record['dateWhitespaceNeutralScore'],error=record.get('error')))
target=ROOT/'tests/models/context-window-20261206/summary.json'
target.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
