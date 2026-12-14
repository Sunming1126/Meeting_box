import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
data=json.loads((root/'tests/models/context-speed-20261206/analysis.json').read_text(encoding='utf-8'))
assert data['complete'] and data['productionRestored']
assert data['outputTokensMatchedByRound']
assert len(data['trials'])==24 and all(row['trials']==3 for row in data['medians'])
summary={(row['context'],row['bucket']):row for row in data['medians']}
rows=[];prefill=[]
for bucket,label in [(1024,'约1K'),(2048,'约2K'),(3072,'约3K'),(3968,'接近4K')]:
    a,b=summary[4096,bucket],summary[16384,bucket]
    change=(b['totalSeconds']/a['totalSeconds']-1)*100
    rows.append(f"| {label} | {a['inputTokens']} | {a['totalSeconds']:.3f}秒 | {b['totalSeconds']:.3f}秒 | {change:+.2f}% |")
    prefill.append(f"| {a['inputTokens']} | {a['prefillSeconds']:.3f} / {b['prefillSeconds']:.3f} | {a['firstTokenSeconds']:.3f} / {b['firstTokenSeconds']:.3f} | {a['generationTokensPerSecond']:.3f} / {b['generationTokensPerSecond']:.3f} | {a['maxObservedRssMiB']:.1f} / {b['maxObservedRssMiB']:.1f} |")
temperatures=[t['maxTemperatureC'] for t in data['trials']]
max_change=max(abs(row['totalChangePercent']) for row in data['comparisons'])
memory_deltas=[summary[16384,b]['maxObservedRssMiB']-summary[4096,b]['maxObservedRssMiB'] for b in (1024,2048,3072,3968)]
outputs={str(bucket):sorted({t['outputTokens'] for t in data['trials'] if t['bucket']==bucket}) for bucket in (1024,2048,3072,3968)}
text=f'''# 4K与16K窗口处理同一输入的速度对照

日期：2026-12-06。已完成24次正式计时，每种窗口×4种输入×3轮；正式服务已恢复原2B/2048配置。

## 结论

这组匹配输入测试中，4K与16K运行窗口耗时接近，四档总耗时中位数差异的绝对值最大为{max_change:.2f}%。这是3轮描述性对照，不是对所有任务、所有硬件或统计等效性的证明。

| 输入档位 | 实际总输入token | 4K窗口总耗时中位数 | 16K窗口总耗时中位数 | 16K相对变化 |
|---|---:|---:|---:|---:|
'''+ '\n'.join(rows)+f'''

4K窗口指4096，16K窗口指16384。输入计数包含系统提示、材料、问题和模板。最后一档选择3967而非4096，为输出保留空间；不将截断或滑动窗口后的结果混入公平比较。其余档位的少量差额来自完整中文段落的20 token粒度。

## 条件与控制

- 同一RK3588 8GB、Qwen3.5-2B W8A8、RKLLM1.3.1、NPU驱动0.9.8。原模型标称262144，当前转换文件上限16384；本次比较实际运行配置4096与16384，正式配置仍2048。
- 使用重复中文会议回顾文本和固定四项核对信息，温度0、关闭思考、max_tokens64。每个输入档位的请求字节SHA256在两种窗口及三轮之间完全一致，实际输入token数也一致；每请求清空KV、keep_history=0，避免前缀缓存或历史复用。
- 三轮窗口顺序为4K→16K、16K→4K、4K→16K；输入顺序分别升序、降序、交错。每次加载后预热，另有初始token校准，7次预热/校准不计入24次正式计时。
- 完整保留原语音识别服务常驻，但没有同时执行识别。测试使用隔离数据目录；仅测试服务副本放宽HTTP字节限制，正式模型、代码、数据、频率、驱动均不改。
- max_tokens只是上限。各输入档位实际输出token集合为{json.dumps(outputs,ensure_ascii=False)}，配对比较时两种窗口输出长度一致；不同输入档位之间不强称输出长度相同。
- 每秒采样系统内存、温度/CPU频率，约每4秒采样模型进程RSS。正式计时样本的最高温度范围为{min(temperatures):.1f}～{max(temperatures):.1f}℃，未人为调整频率。RSS为共享内存体系下的模型进程工作集，不是独立显卡显存。

## 分阶段指标

各项均为3轮中位数，单元格为“4K / 16K”。首字等待为原生服务记录，总耗时包括请求及返回的本机HTTP开销，prefill/生成来自RKLLM原生性能回调。

| 实际输入token | Prefill秒（4K / 16K） | 首字等待秒（4K / 16K） | 生成token/s（4K / 16K） | 采样最高RSS MiB（4K / 16K） |
|---|---:|---:|---:|---:|
'''+ '\n'.join(prefill)+f'''

这组测试16K的采样RSS比4K多约{min(memory_deltas):.1f}～{max(memory_deltas):.1f}MiB；窗口备用容量主要增加缓存占用，未按空余12K token填空白计算。耗时明显随实际输入从约1K增加到约4K而增长，与此前真实输入接近16K需要约6.5分钟的结果不矛盾。

## 证据与恢复

全部原始请求、响应、原生指标、每秒内存/温度、预热校准和各次容器日志见tests/models/context-speed-20261206/。results.json是原始运行记录，analysis.json保存每次结果、计时范围、输入哈希校验与中位数；不挑选最快一轮。

测试结束已清理临时容器，正式rk3588-meeting恢复原Qwen3.5-2B/2048并完成手机接口健康检查；没有自动将产品切换为16K。本报告测容量配置对速度的影响，不将合成材料的四字段提取当作真实会议总结质量验收。
'''
target=root/'docs/4K与16K同输入速度对照_20261206.md';target.write_text(text,encoding='utf-8');print(target)
