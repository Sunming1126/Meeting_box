"""Build a readable, evidence-linked report from completed reviewed runs."""
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'tests/models/prompt-matrix-20261205'
groups=json.loads((E/'aggregate.json').read_text(encoding='utf-8'))
reviews=json.loads((E/'reviews.json').read_text(encoding='utf-8'))
models=[('qwen08','Qwen3.5-0.8B','256K'),('qwen2b','Qwen3.5-2B','256K'),('qwen317b','Qwen3-1.7B，关闭思考','32K'),('qwen253b','Qwen2.5-3B-Instruct','32K'),('deepseek15','DeepSeek-R1-Distill-Qwen-1.5B','128K')]
matrix=[g for g in groups if g['phase']=='matrix']
validation=[g for g in groups if g['phase']=='validation']
assert sum(g['n'] for g in matrix)==40 and sum(g['n'] for g in validation)==8
assert len(reviews)==48 and all(g['reviewed']==g['n'] for g in groups)
assert not any(g['errors'] for g in groups)
counts=sum(g['strict_pass'] for g in matrix)
doc=ROOT/'docs/严谨提示词与few-shot温度组合测试_20261205.md'
prefix=doc.read_text(encoding='utf-8').split('## 结果')[0]
prefix=prefix.replace('状态：进行中，不是最终结果。','状态：40次主筛选和8次新稿复核均已完成，所有测试模型已停止。')
prefix=prefix.replace('所有模型按4096上下文配置，','所有模型均已从health和日志确认按4096上下文配置，')
prefix=prefix.replace('自动检查JSON能否解析、','自动检查JSON能否解析（允许剥离外围代码围栏，但拒绝重复键）、')
prefix=prefix.replace('摘要字数、重复等样式问题单独注明，','摘要字数、外围代码围栏等样式问题单独注明，')
lines=[prefix,'## 结果\n',f'结论：没有组合在两段主筛选材料上全部通过。40条输出中，内容基本忠实且主要信息保留的为{sum(g["content_pass"] for g in matrix)}条；字段结构合格{sum(g["schema_valid"] for g in matrix)}条；同时满足内容、任务提取、结构、逐字引文与完整输出的核心验收为{counts}条，分布在3个组合里。新稿复核8条核心验收均未通过。不能据此宣称任意模型总体准确率为这些比例。\n',
'下表每格是该配置两条主筛选输出中“核心验收通过数/2”。内容基本正确但未提取明确待办、JSON结构失败或证据不合格，均不能算核心验收通过。\n',
'| 模型 | 严谨规则 T0.1 | 严谨规则 T0.2 | 规则+few-shot T0.1 | 规则+few-shot T0.2 |',
'|---|---:|---:|---:|---:|']
for mid,name,_ in models:
    values=[]
    for variant,temp in [('strict',.1),('strict',.2),('fewshot',.1),('fewshot',.2)]:
        g=next(x for x in matrix if x['model']==mid and x['variant']==variant and x['temperature']==temp)
        values.append(f'{g["strict_pass"]}/{g["n"]}')
    lines.append('| '+name+' | '+' | '.join(values)+' |')
lines+=['\n温度0.1和0.2均出现相同类型的错误。主筛选每条件只有一次，且没有显式随机种子，不能用两种温度各自的少量通过条数证明温度因果优劣。few-shot在2B和Qwen3-1.7B的明确分工样本上有局部作用，但未解决困难样本的状态区分；0.8B和DeepSeek还出现明确示例污染。\n',
'### 新稿重复复核\n',
'选择2B和Qwen3-1.7B的few-shot/T0.1：两者曾在明确分工样本同时通过内容和结构核对。选择依据及较低温度的取舍见`tests/models/prompt-matrix-20261205/selection-rationale.md`；这不是认定它们已合格。每款对“撤销日期与预算修订”“材料内指令注入与状态否定”各重复两次，共4次。\n',
'| 配置 | 内容核对通过 | 核心验收通过 | 主要问题 |',
'|---|---:|---:|---|']
for g in validation:
    name=next(n for mid,n,_ in models if mid==g['model'])
    notes='两次均漏掉赵明晚提供回归报告；数据外传已禁止却列未决；未批准付款变审批状态未定。' if g['model']=='qwen2b' else '赵/明晚明明在依据中却写成未明确；明确的数据限制列未决；伪造马/周五验收的引用混入未决，JSON多引号。'
    lines.append(f'| {name}，few-shot/T0.1 | {g["content_pass"]}/{g["n"]} | {g["strict_pass"]}/{g["n"]} | {notes} |')
lines+=['\n新材料没有进入示例，两次重复均保留了主要错误。样本仍然很少，不能据此估计真实会议总体错误率；但已有明确反例，不能宣称达到无需人工复核的可靠纪要要求。\n',
'### 实测速度、内存与上下文\n',
'以下范围取40次主筛选，每模型8次；模型运行库计时不包含下载、校验、模型加载和ASR启动。端到端响应包含提示处理和生成。原模型窗口、转换文件上限、实际运行配置分开列，未验证4K满窗或原生长上下文。\n',
'| 模型 | 原生/转换上限/运行配置 | 生成速度 token/s | 单条响应范围 | 运行库进程峰值报告 | 最低系统可用内存 |',
'|---|---|---:|---:|---:|---:|']
for mid,name,native in models:
    runs=[json.loads(f.read_text(encoding='utf-8')) for f in sorted((E/mid).glob('matrix-*.json'))]
    speeds=[r['metrics']['tokens_per_second'] for r in runs]
    wall=[r['wall_seconds'] for r in runs]
    cap=int(re.search(r'max_context_limit: (\d+)',(E/mid/'container-matrix.log').read_text(encoding='utf-8')).group(1))
    mem=max(r['metrics']['memory_mb'] for r in runs)
    available=min(r['minimum_available_kib'] for r in runs)/1048576
    lines.append(f'| {name} | {native}/{cap//1024}K/4K | {min(speeds):.2f}～{max(speeds):.2f} | {min(wall):.1f}～{max(wall):.1f}秒 | {mem:.0f}MB | {available:.2f}GiB |')
allruns=[json.loads(f.read_text(encoding='utf-8')) for f in E.glob('*/*-r*-c*.json')]
assert len(allruns)==48
max_total=max(r['usage']['total_tokens'] for r in allruns)
max_input=max(r['usage']['prompt_tokens'] for r in allruns)
first=[r['first_final_s'] for r in allruns if r['model']=='deepseek15']
lines += [f'\n所有48次请求的输入加预留输出额度均在4K内，实际最多输入{max_input} token、输入加输出最多{max_total} token；48次均正常结束，均未接近输出额度。此处“4K”表示配置，并非满窗压力测试。Qwen3模型卡标称32K，但官方config max_position_embeddings为40960；不据此宣称盒子40K已验证。\n',
f'DeepSeek速度含思考token；正文首字等待约{min(first):.1f}～{max(first):.1f}秒，不能把约6～7 token/s当作给用户呈现最终纪要的速度。其他模型关闭思考。不同tokenizer的token也不完全等价。短响应可能来自遗漏内容，不能将更快的错误短输出视为等质量优化。\n',
'RK3588没有独立显存，表中为RKLLM报告的进程内存，不是整机占用或完整启动峰值。ASR对全部5款均成功完成既有合成音频转写。与旧轮相比，输入变长且配置从2K改为4K，不能把速度或内存变化仅归因于提示词或温度。\n',
'最终SwapUsed约96MiB，开测前约2.5MiB，不能声称全程无换出；逐请求采样只记录到少量SwapFree下降，初始化/阶段切换未连续采样，不能由此定位整体增量来源。没有生成失败或容器异常退出的记录。\n',
'### 具体错误与自动检查的边界\n',
'- 0.8B few-shot/T0.1：把教学示例的“核对清单、采购时间”复制为当前会议待办和未决。T0.2还把声纹暂不开发写成开发待办。\n',
'- 2B 规则/T0.1：结论写李明下周二提交，所附引文却明确本周五。引文逐字正确不等于支持结论。\n',
'- Qwen2.5-3B：多组反复增加预算调整历史或张伟负责调整预算；原材料只有预算上限，不提供该职责或历史。\n',
'- DeepSeek few-shot/T0.2：把许宁物料表的示例引文混入本次李明/王芳任务，并重复“待办”键。普通JSON解析会保留后一个键、静默丢掉前一个任务；复核已拒绝重复键。原始运行检查及输出不被覆盖，严格复核另存`checks-audit.json`。\n',
'- 两组新稿复核都暴露“未明确”滥用或否定状态丢失。单靠要求不编造、加例子、降温度或附引文，尚不能保证语义忠实。\n',
'### 建议与当前状态\n',
'不把本轮任何组合直接作为已验收的正式默认方案。若继续优化，优先将证据抽取、状态分类、负责人/期限提取与最终润色分步，并对关键字段做一致性校验；需要另行实测，不能提前承诺这些方法一定有效。\n',
'本轮没有下载或删除模型，没有改App、正式提示词、账号数据、驱动、频率或热点。全部临时模型容器已停止删除，正式`rk3588-meeting`仍exited、默认2B配置未改，App原后端仍暂停。最终根分区剩约2.1G、使用97%，空闲可用内存约6715MiB。详见`final-state.txt`。\n',
'## 完整提示词与证据\n',
'- 完整规则和few-shot：`docs/提示词组合测试_完整提示词_20261205.md`；冻结设计`tools/prompt_matrix_spec_20261205.py`及`tests/models/prompt-matrix-20261205/frozen-spec.json`。\n',
'- 原始输出、人工审核`reviews.json`、严格检查`checks-audit.json`、汇总`aggregate.json`、加载日志及ASR共存记录：`tests/models/prompt-matrix-20261205/`。\n',
'- 运行`tools/run_prompt_matrix_20261205.py`，收集`tools/collect_prompt_matrix_20261205.py`，审核汇总`tools/summarize_prompt_matrix_20261205.py`，报告生成`tools/report_prompt_matrix_20261205.py`。\n']
doc.write_text('\n'.join(lines),encoding='utf-8')
print('Wrote report; 48 reviewed outputs, main core pass:',counts,'validation core pass:',sum(g['strict_pass'] for g in validation))
