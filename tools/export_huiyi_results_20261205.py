"""Export actual original-client runs without treating parsing as factual validation."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'tests/huiyi'
NAMES={'qwen08':'Qwen3.5-0.8B','qwen2b':'Qwen3.5-2B','qwen317b':'Qwen3-1.7B（关闭思考）','qwen253b':'Qwen2.5-3B-Instruct','deepseek15':'DeepSeek-R1-Distill-Qwen-1.5B'}

def main():
    rows=[];prompts={}
    text=['# HuiYi 原版安卓客户端：逐次原始输出与显示结果','',
          '这是合成短稿测试；JSON解析成功不代表事实正确。c1/c2直接注入固定逐字稿隔离LLM变量；asr是原App实际离线识别31.69秒合成音频所得的四段文本。',
          '全部使用通用会议模板、温度0.2、运行上下文4096、后端默认输出上限1536。原客户端未发送max_tokens。','']
    for model,name in NAMES.items():
        for case in ['c1','c2','asr']:
            f=E/'results'/model/(case+'.json')
            if not f.exists():continue
            result=json.loads(f.read_text(encoding='utf-8'))
            reqs=[json.loads((E/'requests'/r).read_text(encoding='utf-8')) for r in result['request_files']]
            reqs=[r for r in reqs if r.get('request',{}).get('messages',[])[-1].get('content')!='hi']
            for i,r in enumerate(reqs):
                prompts.setdefault(case,r['request'])
                response=r.get('response',{});m=response.get('metrics',{});u=response.get('usage',{})
                choices=response.get('choices',[])
                content=choices[0].get('message',{}).get('content','') if choices else json.dumps(response,ensure_ascii=False)
                row={'model':model,'case':case,'client_status':result['client_status'],'ui_seconds':result['ui_seconds'],
                     'wall_seconds':r['wall_seconds'],'metrics':m,'usage':u,'finish_reason':choices[0].get('finish_reason') if choices else None,
                     'request_file':result['request_files'][i],'notes':result['session'].get('notes')}
                rows.append(row)
                text.extend([f'## {name} / {case}','',f"客户端：{result['client_status']}；UI等待 {result['ui_seconds']:.2f}s；后端 {r['wall_seconds']:.2f}s；{m.get('tokens_per_second',0):.2f} token/s；内存报告 {m.get('memory_mb',0):.1f}MB；结束原因 {row['finish_reason']}。",'',
                    '### 输入逐字稿','',*['- '+l['src'] for l in result['session']['lines']],'','### 后端原始正文','','```json',content,'```','','### App实际保存的纪要','','```json',json.dumps(row['notes'],ensure_ascii=False,indent=2),'```',''])
    (E/'comparison-data.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    (E/'default-prompts.json').write_text(json.dumps(prompts,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'docs/HuiYi模型逐次完整输出_20261205.md').write_text('\n'.join(text),encoding='utf-8')
    table=['| 模型 | 生成token/s | 后端耗时秒（c1 / c2 / asr） | RKLLM报告内存MB | App显示成功 |',
           '|---|---:|---|---:|---:|']
    for model,name in NAMES.items():
        group=[r for r in rows if r['model']==model]
        if not group:continue
        speed=[r['metrics'].get('tokens_per_second',0) for r in group]
        memory=[r['metrics'].get('memory_mb',0) for r in group]
        seconds=' / '.join(f"{r['wall_seconds']:.2f}" for r in group)
        displayed=sum(r['client_status']=='displayed' for r in group)
        table.append(f"| {name} | {min(speed):.2f}–{max(speed):.2f} | {seconds} | {min(memory):.0f}–{max(memory):.0f} | {displayed}/{len(group)} |")
    (E/'performance-table.md').write_text('\n'.join(table)+'\n',encoding='utf-8')
    for r in rows:
        print(r['model'],r['case'],r['client_status'],round(r['wall_seconds'],2),round(r['metrics'].get('tokens_per_second',0),2),r['finish_reason'])

if __name__=='__main__':main()
