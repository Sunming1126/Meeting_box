"""Derive a maximum-window Chinese-text follow-up from the same isolated harness."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=(root/'tools/test_context_window_20261206.py').read_text(encoding='utf-8')
source=source.replace("/home/sinz/context-window-20261206","/home/sinz/context-meeting-20261206")
source=source.replace("(' a'*left)","('记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\\n'*left)")
source=source.replace("(' a'*right)","('记录核对：本段仅复核设备清单和已完成测试，不新增任务或日期。\\n'*right)")
source=source.replace('for context in (2048,4096,8192,16384,32768):','for context in (16384,):')
old="""        calibration=infer(level,'calibration',256,limit=8)
        if 'actualPromptTokens' not in calibration or calibration['safetyStop']:
            cleanup();continue
        overhead=calibration['actualPromptTokens']-256
        level['calibratedOverheadTokens']=overhead
        repeats=context-192-overhead
        test=infer(level,'near-full-retrieval',repeats,expected=context-192)
"""
new="""        calibration=infer(level,'calibration-8-lines',8,limit=8)
        second=infer(level,'calibration-16-lines',16,limit=8)
        if 'actualPromptTokens' not in calibration or 'actualPromptTokens' not in second:
            cleanup();continue
        slope=(second['actualPromptTokens']-calibration['actualPromptTokens'])/8
        overhead=calibration['actualPromptTokens']-8*slope
        assert slope>1
        repeats=int((context-256-overhead)//slope)
        expected=int(overhead+repeats*slope)
        level['tokensPerFillerLine']=slope
        level['calibratedOverheadTokens']=overhead
        test=infer(level,'near-full-chinese-retrieval',repeats,expected=expected)
"""
assert old in source
source=source.replace(old,new)
source=source.replace("if context==16384 and test.get('actualPromptTokens')==context-192 and not test.get('error'):","if context==16384 and test.get('inputCountMatches') and not test.get('error'):")
source=source.replace("'syntheticOnly':True,'asrResident':True","'syntheticOnly':True,'filler':'repeated Chinese meeting-like review records, not natural meeting transcript','asrResident':True")
target=root/'tools/test_context_meeting_20261206.py'
compile(source,str(target),'exec');target.write_text(source,encoding='utf-8')
print(target)
