"""Explicit source allowlist: excludes weights, recordings, databases and signing credentials."""
import hashlib
import json
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'releases/mobile/v1.4.0';DEST.mkdir(parents=True,exist_ok=True)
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
files={file for file in files if file.name!='GeneratedPluginRegistrant.java'}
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
for name in ['build_meeting_context.py','prefetch_mobile_sqlite_20261206.py']:add(ROOT/'tools'/name)
tree(ROOT/'tests/mobile_offline',{'.py'})
for file in files:
    assert file.resolve().is_relative_to(ROOT)
    assert not any(part in ('.secrets','.git','.gradle') for part in file.parts)
    assert file.suffix not in ('.onnx','.rkllm','.gguf','.sqlite','.sqlite3','.jks','.keystore','.pcm','.wav')
    assert file.name not in ('key.properties','local.properties','android-signing.json')
manifest={file.relative_to(ROOT).as_posix():hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(files)}
target=DEST/'盒子会议-v1.4.0-源码与部署.zip'
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as archive:
    for file in sorted(files):archive.write(file,file.relative_to(ROOT).as_posix())
    archive.writestr('SOURCE_SHA256.json',json.dumps(manifest,ensure_ascii=False,indent=2))
    archive.writestr('先读我.txt','手机安装APK后，首次需从新版盒子初始化约241MB模型。\n使用与升级说明：docs/mobile-offline-upgrade/新版使用与部署说明.md\n本包是源码与增量Docker构建目录，不含基础镜像、模型、录音、数据库或签名私钥。\n增量镜像需已有rk3588-meeting:1.0，进入docker/context后执行docker build --network=none -f Dockerfile.update -t rk3588-meeting:1.4 .\n自行签名构建需配置自己的android/key.properties，不能覆盖安装另一签名的旧App。\n')
print(json.dumps({'file':str(target),'files':len(files),'bytes':target.stat().st_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()},ensure_ascii=False))
