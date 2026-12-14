"""Publish captured final answers verbatim, without re-generation or JSON repair."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'tests/models/prompt-matrix-20261205'
OUT=ROOT/'docs/模型总结原文_20261205'
OUT.mkdir(exist_ok=True)
spec=json.loads((E/'frozen-spec.json').read_text(encoding='utf-8'))
models=[('qwen08','Qwen3.5-0.8B','256K','16K'),('qwen2b','Qwen3.5-2B','256K','16K'),('qwen317b','Qwen3-1.7B（关闭思考）','32K','4K'),('qwen253b','Qwen2.5-3B-Instruct','32K','4K'),('deepseek15','DeepSeek-R1-Distill-Qwen-1.5B','128K','4K')]
configs=[('strict',.1),('strict',.2),('fewshot',.1),('fewshot',.2)]
all_runs=[]
for f in E.glob('*/*-r*-c*.json'):
    r=json.loads(f.read_text(encoding='utf-8'))
    r['_file']=f
    all_runs.append(r)
assert len(all_runs)==48
intro='''本文件收录2026-12-05最近一轮提示词/温度组合测试的最终总结正文，不是重新生成，也没有修正文中的事实错误、漏项、引文错误、重复JSON键或损坏格式。DeepSeek只展示最终总结正文，不展示思考过程。每条均可回到原始结果JSON核对。

四组主测试配置为：严谨提示词/T0.1、严谨提示词/T0.2、严谨提示词+few-shot/T0.1、严谨提示词+few-shot/T0.2。每组两段会议；2B和Qwen3-1.7B另有新稿复核，各两段×两次。所有模型配置4K上下文，未验证4K满窗或原生长窗口；ASR同时常驻。非思考模型最多600输出token，DeepSeek最多1536（含思考）。正文外的速度、内存和编号是整理标注，不是模型生成内容。内存为RKLLM报告的进程内存，不是独立显存。
'''
def materials():
    out=['## 测试材料\n']
    for label,key in [('主测试','screening_cases'),('新稿复核','validation_cases')]:
        for i,(name,text) in enumerate(spec[key],1):
            out += [f'### {label}会议{i}：{name}\n','> '+text+'\n']
    return '\n'.join(out)

def answer(r,heading_level=3):
    m=r.get('metrics',{});u=r.get('usage',{})
    source=r['_file'].resolve().as_posix()
    text=r.get('final_text','')
    # A four-backtick outer fence preserves DeepSeek's own triple-backtick fences.
    fence='`'*max(4,max((len(x) for x in __import__('re').findall(r'`+',text)),default=0)+1)
    title=('主测试' if r['phase']=='matrix' else f'新稿复核，第{r["repeat"]+1}次')+'：'+r['case']
    out=[f'{"#"*heading_level} {title}\n',
         f'实测响应 {r["wall_seconds"]:.2f}秒；生成 {m.get("tokens_per_second",0):.2f} token/s；输出 {u.get("completion_tokens",0)} token；进程内存报告 {m.get("memory_mb",0):.0f}MB。'+('速度与输出token数包含思考过程。' if r['reasoning'] else ''),
         f'\n[原始测试记录]({source})\n',
         fence+'text\n'+text+'\n'+fence+'\n']
    assert text in '\n'.join(out)
    return '\n'.join(out)

sections=[];manifest=[]
for mid,name,native,converted in models:
    runs=[r for r in all_runs if r['model']==mid]
    body=[f'# {name}：生成总结原文\n',intro,f'上下文：原模型标称{native}／转换文件上限{converted}／本轮实际配置4K。'+(' Qwen3官方配置中的max_position_embeddings为40960，与模型卡32K不同，本轮未验证该长窗口。' if mid=='qwen317b' else '')+'\n',materials(),'## 主测试输出\n']
    model_sections=[]
    for variant,temp in configs:
        config_name=('严谨规则＋few-shot' if variant=='fewshot' else '严谨规则')+f'，温度{temp:.1f}'
        selected=sorted([r for r in runs if r['phase']=='matrix' and r['variant']==variant and r['temperature']==temp],key=lambda r: [c[0] for c in spec['screening_cases']].index(r['case']))
        assert len(selected)==2
        section=['## '+config_name+'\n']+[answer(r) for r in selected]
        body+=section;model_sections+=section
    val=sorted([r for r in runs if r['phase']=='validation'],key=lambda r:(r['repeat'],[c[0] for c in spec['validation_cases']].index(r['case'])))
    if val:
        assert len(val)==4
        section=['## 新稿复核：严谨规则＋few-shot，温度0.1\n']+[answer(r) for r in val]
        body+=section;model_sections+=section
    filename=mid+'.md'
    output=OUT/filename
    output.write_text('\n'.join(body),encoding='utf-8')
    sections += ['\n---\n',f'# {name}\n',f'原生{native}／转换上限{converted}／配置4K；共{len(runs)}条。\n']+model_sections
    manifest.append({'model':mid,'name':name,'file':filename,'count':len(runs),'answers':[{'source':r['_file'].relative_to(ROOT).as_posix(),'final_text_sha256':hashlib.sha256(r['final_text'].encode()).hexdigest()} for r in runs]})
index=['# 各模型生成总结原文：全部48条\n',intro,'## 按模型阅读\n']
for item in manifest:
    index.append(f'- [{item["name"]}：{item["count"]}条]({item["file"]})')
index += ['\n'+materials()] + sections
(OUT/'全部48条总结原文.md').write_text('\n'.join(index),encoding='utf-8')
(OUT/'导出校验清单.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
assert sum(x['count'] for x in manifest)==48
combined=(OUT/'全部48条总结原文.md').read_text(encoding='utf-8')
assert all(r['final_text'] in combined for r in all_runs)
print(json.dumps({'output':str(OUT),'models':[(x['name'],x['count']) for x in manifest],'verified_verbatim_answers':48},ensure_ascii=False))
