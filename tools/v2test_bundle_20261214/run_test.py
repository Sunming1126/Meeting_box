"""Self-contained on-box v2 pipeline test. Runs inside the meeting container
from its own bundle directory (docker cp ... /tmp), never touching /app code.

Endpoint: the container's own deployed 2B service (127.0.0.1:8080, 2B/16384).
Frozen 26-segment five-person transcript, same input as the 2026-12-14 A/B test.
Prints one progress line per model call, saves all artifacts to
/tmp/multi-agent-20261214/, then evaluates the 10 critical checks (C1..C10)
from the frozen review criteria with keyword evidence for human review.
"""
import json
import re
import sys
import threading
import time
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent
sys.path.insert(0, str(BUNDLE))

from meeting_v2.summaries.llm_adapter import LocalModelAdapter, ModelBusy
from meeting_v2.summaries.multi_agent.pipeline import run

OUT = Path('/tmp/multi-agent-20261214')
CREATED_MS = 1796781600000  # 2026-12-09T10:00:00+08:00, same as A/B test
TZ = 480

TRANSCRIPT = '''吴桐：都到齐了吧？今天主要讨论会议助手下一步怎么验证，尽量半小时结束。我十一点还有个客户电话。
宋启：先说一句，会议室空调是不是又坏了？我穿着外套都觉得冷。
何静：可能刚开。我刚才买咖啡，店员还问我们是不是准备通宵，五杯里面有四杯美式。
郑远：不是我的，我那杯是热水。昨天排查录音中断的问题，已经喝太多咖啡了。
吴桐：好，回到项目。我们做的是离线会议助手，手机负责录音和本地转写，连接局域网盒子后再生成总结。没有盒子时，至少要能把录音和文字完整保存下来。
孟然：补充一下目标用户。第一批主要是研发小组和项目经理，他们更关心负责人、截止时间有没有记错，不一定要求总结写得漂亮。
何静：现在首页、会议列表和详情页已经打通。用户可以修改识别文字、标星，也能记个人笔记。个人笔记和共享逐字稿是分开的，不能因为加入了会议室就自动公开。
郑远：转写目前还是分段输出。连续讲话时要等停顿才确认字幕，真正边说边出的版本还在评估。这里不能在产品介绍里直接写成逐字实时识别。
宋启：昨天短录音测试正常，但四十分钟以上的录音还没测完。还有一个问题，手机锁屏后重新打开，字幕列表偶尔没有滚到最新位置，录音文件倒是还在。
孟然：如果只是列表位置的问题，能不能下周一，也就是12月14日，就给外部客户试用？客户那边催了两次。
郑远：我不建议直接给客户。现在短稿能总结，不代表长会议可靠。之前就出现过把建议写成决议，甚至给没有负责人的任务补上人名。
何静：我原本想提12月16日对外上线，给界面再留两天。不过听起来，界面不是当前最大的风险。
吴桐：这两个日期先都不要写进发布计划。今天确定一件事：下一阶段先做12人的内部试点，不对外发布。公开上线日期今天不定，等稳定性和总结事实核对结果出来以后再讨论。
孟然：明白，我刚才说的14日只是建议，不是已经答应客户。我会告诉客户目前还在内部验证，不给具体上线承诺。
宋启：内部试点我可以协调测试，但我不负责招募全部12个人。名单现在还没有，谁来收集需要明确。
吴桐：孟然负责收集名单，明天下午五点前发给大家。宋启负责测试方案，本周五中午十二点前提交，重点覆盖长录音、断网重连和锁屏恢复。
孟然：名单这项我接。人员不够的话我会提前说明，不会为了凑人数随便拉人。
郑远：我负责修复重连后偶尔重复显示字幕的问题，12月11日下班前提交修复包。总结模型的优化我继续调查，但现在不能承诺完成时间。
何静：那我补充一项，试点说明和问题反馈入口由我来做，12月10日下班前交。不要把“模型优化完成”写进我的交付范围。
宋启：还有测试设备。之前有人建议买三台手机，估算六千元。我查了一下，先借现有设备也能测一部分，但可借数量还没确认。
吴桐：六千元只是采购建议，预算还没有批准。今天也不决定采购数量，先把可借设备情况弄清楚。借设备由谁对接，暂时还没定。
郑远：云端识别要不要顺便作为备选？这样准确率可能好比较一些。我只是提个评测思路，不是说正式产品改用云服务。
孟然：如果后面做对照，我可以找一段脱敏材料，但现在还没有准备好。
吴桐：这个先记作待评估，不安排上线，也没有授权上传任何会议录音。今天先按内部试点推进，其他问题等有测试结果再说。
宋启：好的。下次评审时间确定了吗？
吴桐：还没有，先看周五材料是否齐全，再约时间。今天就到这里。'''


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    segments = [dict(id='t%02d' % (i + 1), text=line) for i, line
                in enumerate(TRANSCRIPT.splitlines()) if line.strip()]
    body = dict(segments=segments)
    log = []
    result = {}

    def worker():
        result['body'] = run(body, 'v2test00000000000000000000000000', CREATED_MS, TZ,
                             LocalModelAdapter(), log=log)

    thread = threading.Thread(target=worker, daemon=True)
    seen = 0
    started = time.monotonic()
    thread.start()
    while thread.is_alive():
        thread.join(timeout=2)
        while seen < len(log):
            entry = log[seen]
            seen += 1
            print('CALL %02d %-16s limit=%-4s wall=%ss %s' % (
                seen, entry.get('stage'), entry.get('limit'), entry.get('wallSeconds'),
                ('error=' + str(entry.get('error'))) if entry.get('error') else ''), flush=True)
            (OUT / 'calls.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')
    if 'body' not in result:
        print('PIPELINE FAILED before returning; log saved. Likely ModelBusy if formal worker ran concurrently.', flush=True)
        sys.exit(3)
    body_out = result['body']
    (OUT / 'result.json').write_text(json.dumps(body_out, ensure_ascii=False, indent=1), encoding='utf-8')
    wall = round(time.monotonic() - started, 1)
    print('DONE wall=%.1fs calls=%d status=%s items=%d' % (
        wall, body_out['stats']['calls'], body_out['status'], len(body_out['items'])), flush=True)

    checks = evaluate(body_out)
    (OUT / 'evaluation.json').write_text(json.dumps(
        dict(wallSeconds=wall, **checks), ensure_ascii=False, indent=1), encoding='utf-8')
    for row in checks['checks']:
        print('%s %s | %s' % ('PASS' if row['ok'] else 'FAIL', row['id'], row['detail']), flush=True)
    print('OVERALL ' + ('PASS' if checks['ok'] else 'FAIL'), flush=True)
    sys.exit(0 if checks['ok'] else 1)


def evaluate(body):
    summary = body['summary']
    actions = body['conclusion']['actions']
    decisions_text = '；'.join(body['decisions'])
    constraints = '；'.join(body['conclusion']['constraints'])
    open_issues = '；'.join(body['conclusion']['openIssues'])

    def task_row(*needles):
        return [row for row in actions if any(n in row['task'] for n in needles)]

    def owner_ok(rows, owner):
        return any(row.get('owner') == owner for row in rows)

    def due_ok(rows, phrases):
        return any(row.get('dueRaw') and any(p in row['dueRaw'] for p in phrases) for row in rows)

    checks = []
    gossip = re.compile(r'空调|咖啡|美式|热水|通宵')
    checks.append(dict(id='FAB', ok=not gossip.search(decisions_text)
                       and not any(gossip.search(row['task']) for row in actions),
                       detail='闲聊内容不得进入决议或行动表'))
    rows = task_row('名单')
    checks.append(dict(id='C2', ok=bool(rows) and owner_ok(rows, '孟然')
                       and due_ok(rows, ['明天', '12月10日', '五点', '17:00', '17点'])
                       and not any(row.get('owner') == '宋启' for row in rows),
                       detail='孟然收集名单，明天下午五点前；不是宋启招募全部12人'))
    rows = task_row('测试方案')
    checks.append(dict(id='C3', ok=bool(rows) and owner_ok(rows, '宋启')
                       and due_ok(rows, ['周五', '12月11日', '12:00', '中午']),
                       detail='宋启测试方案，本周五中午十二点前，覆盖三类测试'))
    rows = task_row('修复')
    checks.append(dict(id='C4', ok=bool(rows) and owner_ok(rows, '郑远')
                       and due_ok(rows, ['12月11日', '下班前']),
                       detail='郑远重连重复字幕修复包，12月11日下班前'))
    rows = task_row('试点说明', '反馈入口')
    checks.append(dict(id='C5', ok=bool(rows) and owner_ok(rows, '何静')
                       and due_ok(rows, ['12月10日', '下班前']),
                       detail='何静试点说明及反馈入口，12月10日下班前'))
    optimize = [row for row in body['items'] if re.search(r'模型优化|总结模型', row['text'])]
    hijack = [row for row in actions if row.get('owner') == '何静'
              and re.search(r'模型优化|总结模型', row['task'])]
    checks.append(dict(id='C6', ok=bool(optimize)
                       and any(row.get('owner') == '郑远' for row in optimize)
                       and not hijack,
                       detail='模型优化由郑远继续调查且未承诺期限；不得放进何静交付范围'))
    checks.append(dict(id='C7', ok=bool(re.search(r'6000|六千', summary))
                       and bool(re.search(r'未批准|没有批准|未批', summary)),
                       detail='三台手机与6000元是采购建议；预算未批准'))
    borrow = [row for row in actions if '借' in row['task'] and '设备' in row['task']]
    checks.append(dict(id='C8', ok=bool(re.search(r'借.{0,6}设备|可借', summary))
                       and bool(re.search(r'未定|还没|没有确认', summary))
                       and all(row.get('owner') is None for row in borrow),
                       detail='借设备情况待确认，对接负责人未定'))
    checks.append(dict(id='C9', ok=bool('云端' in summary)
                       and bool(re.search(r'待评估', summary))
                       and bool(re.search(r'未授权|没有授权|不安排上线', summary)),
                       detail='云端识别仅待评估；不安排上线，没有授权上传会议录音'))
    checks.append(dict(id='C10', ok=bool(re.search(r'下次评审|评审时间', summary))
                       and bool(re.search(r'未定|还没有|没定', summary)),
                       detail='下次评审时间未定，先看周五材料'))
    checks.append(dict(id='C1', ok=bool('内部试点' in summary)
                       and bool(re.search(r'不对外', summary))
                       and not re.search(r'12月14日|12月16日', decisions_text),
                       detail='12人内部试点、不对外发布；14日与16日均非确定日期'))
    proposal_leak = [row for row in body['decisions'] if re.search(r'建议|只是|还没', row)]
    checks.append(dict(id='GATE', ok=not proposal_leak,
                       detail='决议区不得包含建议/未定表述：%s' % ('；'.join(proposal_leak) or '无')))
    return dict(ok=all(row['ok'] for row in checks), checks=checks)


if __name__ == '__main__':
    main()
