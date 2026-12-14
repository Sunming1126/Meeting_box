"""Collect matched-input benchmark and calculate descriptive medians, retaining every trial."""
import json
import re
import statistics
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
remote='/home/sinz/context-speed-20261206';local=ROOT/'tests/models/context-speed-20261206'
local.mkdir(parents=True,exist_ok=True)
adb=['adb','-s','1f25a7cf58fbe098']
paths=subprocess.check_output(adb+['shell',f"find {remote} -maxdepth 2 -type f \\( -name '*.json' -o -name '*.log' -o -name '*.py' \\)"],text=True).splitlines()
for path in paths:
    path=path.strip()
    if not path.startswith(remote+'/') or '/data/' in path:continue
    destination=local/Path(path).relative_to(remote);destination.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(adb+['pull',path,str(destination)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
data=json.loads((local/'results.json').read_text(encoding='utf-8'))
trials=[]
for level in data['levels']:
    for record in level.get('requests',[]):
        if 'nominalInputBucket' not in record:continue
        response=record['response'];metrics=response['metrics'];answer=record.get('parsed',{})
        samples=json.loads((local/str(level['configuredContext'])/(record['label']+'-memory.json')).read_text())
        temperatures=[s['temperatureMilliC']/1000 for s in samples if 'temperatureMilliC' in s]
        trials.append(dict(context=level['configuredContext'],round=level['round'],block=level['block'],bucket=record['nominalInputBucket'],inputTokens=record['actualPromptTokens'],outputTokens=response['usage']['completion_tokens'],requestSha256=record['requestSha256'],responseText=response['choices'][0]['message']['content'],prefillSeconds=metrics['prefill_ms']/1000,firstTokenSeconds=metrics['first_token_s'],totalSeconds=record['elapsedSeconds'],generationSeconds=metrics['generate_ms']/1000,generationTokensPerSecond=metrics['tokens_per_second'],maxObservedRssMiB=record['maximumObservedRssMiB'],minAvailableMiB=record['minimumAvailableMiB'],maxTemperatureC=max(temperatures,default=0),strictScore=record.get('retrievalScore'),dateWhitespaceNeutralScore=sum([answer.get('code')=='MANGO72',str(answer.get('budget','')).strip() in ('7319','7319元'),answer.get('owner')=='沈岚',re.sub(r'\s+','',str(answer.get('due','')))=='12月18日'])))
summaries=[];comparisons=[]
for bucket in (1024,2048,3072,3968):
    group=[t for t in trials if t['bucket']==bucket]
    assert len({t['requestSha256'] for t in group})<=1,'Mismatched input bytes'
    assert len({t['inputTokens'] for t in group})<=1,'Runtime counted different/truncated inputs'
    by_context={}
    for context in (4096,16384):
        rows=[t for t in group if t['context']==context]
        if not rows:continue
        summary=dict(context=context,bucket=bucket,inputTokens=rows[0]['inputTokens'],trials=len(rows),outputTokens=sorted({t['outputTokens'] for t in rows}),totalRange=[min(t['totalSeconds'] for t in rows),max(t['totalSeconds'] for t in rows)])
        for field in ('totalSeconds','prefillSeconds','firstTokenSeconds','generationSeconds','generationTokensPerSecond','maxObservedRssMiB'):
            summary[field]=statistics.median(t[field] for t in rows)
        summaries.append(summary);by_context[context]=summary
    if len(by_context)==2:
        a,b=by_context[4096],by_context[16384]
        comparisons.append(dict(inputTokens=a['inputTokens'],bucket=bucket,totalChangePercent=(b['totalSeconds']/a['totalSeconds']-1)*100,prefillChangePercent=(b['prefillSeconds']/a['prefillSeconds']-1)*100,decodeSpeedChangePercent=(b['generationTokensPerSecond']/a['generationTokensPerSecond']-1)*100))
output_matches=True
for bucket in (1024,2048,3072,3968):
    for round_id in (1,2,3):
        pair=[t for t in trials if t['bucket']==bucket and t['round']==round_id]
        if len(pair)==2 and pair[0]['outputTokens']!=pair[1]['outputTokens']:output_matches=False
complete=len(trials)==24 and data.get('productionRestored') is True
report=dict(complete=complete,productionRestored=data.get('productionRestored'),inputHashesEqual=True,outputTokensMatchedByRound=output_matches,trials=trials,medians=summaries,comparisons=comparisons,interpretation='Three descriptive repeats per case, no statistical equivalence test; actual 4K input bucket is3967 to reserve generation space')
(local/'analysis.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(complete=complete,trialCount=len(trials),medians=summaries,comparisons=comparisons),ensure_ascii=False,indent=2))
