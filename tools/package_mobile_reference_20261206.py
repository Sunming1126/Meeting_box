"""Explicit source allowlist: excludes weights, recordings, databases and signing credentials."""
import hashlib
import json
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'releases/mobile/v1.6.0';DEST.mkdir(parents=True,exist_ok=True)
files=set()
def add(path):
    if path.is_file():files.add(path)
def tree(directory,suffixes=None):
    for file in directory.rglob('*'):
        if file.is_file() and '__pycache__' not in file.parts and (suffixes is None or file.suffix in suffixes):add(file)
app=ROOT/'apps/meeting_mobile'
for name in ['pubspec.yaml','pubspec.lock','analysis_options.yaml','README.md']:add(app/name)
for name in ['lib','test','integration_test']:tree(app/name,{'.dart'})
for name in ['app/src/main','gradle']:tree(app/'android'/name)
files={file for file in files if file.name!='GeneratedPluginRegistrant.java' and file.suffix != '.onnx'}
for name in ['build.gradle.kts','settings.gradle.kts','gradle.properties','gradlew','gradlew.bat','app/build.gradle.kts']:add(app/'android'/name)
for name in ['server.py','mobile_gateway.py','group_meetings.py','group_audio.py']:add(ROOT/'apps/meeting'/name)
tree(ROOT/'apps/meeting/meeting_v2',{'.py'});tree(ROOT/'apps/meeting/web')
context=ROOT/'docker/context'
add(context/'Dockerfile.update')
for name in ['mobile_gateway.py','group_meetings.py','group_audio.py','supervisor.py','meeting/server.py','llm/server.py']:add(context/'app'/name)
add(ROOT/'deployments/qwen35/server.py')
tree(context/'app/meeting_v2',{'.py'});tree(context/'app/meeting/web')
for name in ['download-models.sh','MODEL_SHA256SUMS','模型下载链接.md','key.properties.example']:add(ROOT/'docker/portable'/name)
tree(ROOT/'docs/mobile-offline-upgrade',{'.md'})
add(ROOT/'docs/16K正式启用与长稿处理_20261206.md')
for name in ['build_meeting_context.py','prefetch_mobile_sqlite_20261206.py','prepare_mobile_asr_assets.py','build_mobile_arm64.ps1']:add(ROOT/'tools'/name)
tree(ROOT/'tests/mobile_offline',{'.py'})
tree(ROOT/'docs/mobile-ui-reference-20261206',{'.md','.png'})
for file in files:
    assert file.resolve().is_relative_to(ROOT)
    assert not any(part in ('.secrets','.git','.gradle') for part in file.parts)
    assert file.suffix not in ('.onnx','.rkllm','.gguf','.sqlite','.sqlite3','.jks','.keystore','.pcm','.wav')
    assert file.name not in ('key.properties','local.properties','android-signing.json')
manifest={file.relative_to(ROOT).as_posix():hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(files)}
target=DEST/'盒子会议-v1.6.0-源码与部署.zip'
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as archive:
    for file in sorted(files):archive.write(file,file.relative_to(ROOT).as_posix())
    archive.writestr('SOURCE_SHA256.json',json.dumps(manifest,ensure_ascii=False,indent=2))
    archive.writestr('先读我.txt','Android安装包已内置约241MB语音识别模型，无需从盒子下载。AI总结仍由局域网盒子完成。\n使用说明：docs/mobile-ui-reference-20261206/实施与验收.md\n源码包不重复包含模型权重；重建前运行python tools/prepare_mobile_asr_assets.py --download，再进入apps/meeting_mobile运行flutter build apk --release --target-platform android-arm64 --split-per-abi。\n自行配置Android SDK、Flutter与自己的发布签名，不能覆盖安装另一签名的旧App。\n盒子沿用现有1.4-16k部署，本轮无需更换容器。包内Docker源码仅供已有基础镜像的开发者参考。\n不含会议数据、账号、录音或签名私钥。\n')
print(json.dumps({'file':str(target),'files':len(files),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()},ensure_ascii=False))
