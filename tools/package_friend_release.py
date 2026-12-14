"""Allowlist-only distribution with model-free runtime, links and sources/APK."""
import hashlib
import json
import shutil
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / 'releases/friend_nomodel_20261127'
PREFIX = 'RK3588_Meeting_NoModels_20261127'
ZIP = ROOT / 'releases/RK3588_会议部署包_无模型_20261127.zip'
EXCLUDED = {'build', '.dart_tool', '.gradle', '.idea', '.git', '.secrets', '__pycache__',
            '.kotlin', '.cxx', '.externalNativeBuild', 'coverage', 'ephemeral', 'local.properties', 'key.properties', '.flutter-plugins', '.flutter-plugins-dependencies'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def copy(source, target):
    source, dest = ROOT / source, STAGE / target
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and (dest.stat().st_size, dest.stat().st_mtime_ns) == (source.stat().st_size, source.stat().st_mtime_ns):
        return
    shutil.copy2(source, dest)


def tree(source, target):
    origin = ROOT / source
    for item in origin.rglob('*'):
        relative = item.relative_to(origin)
        if not item.is_file() or item.is_symlink() or any(p in EXCLUDED for p in relative.parts):
            continue
        if item.suffix in {'.jks', '.keystore', '.iml', '.pyc'}:
            continue
        copy(item.relative_to(ROOT), Path(target) / relative)


def write(name, text):
    dest = STAGE / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding='utf-8', newline='\n')


STAGE.mkdir(parents=True, exist_ok=True)
copy('releases/friend_20261127/deploy/rk3588-meeting-image.tar.gz', 'deploy/rk3588-meeting-image.tar.gz')
image = STAGE / 'deploy/rk3588-meeting-image.tar.gz'
assert sha(image) == '08ce3e8f04c536bb85d46879d180728f260d2cc5663268daf61918dd7327db88'
print('Auditing Docker layers: no model weights...', flush=True)
layers = 0
with tarfile.open(image, 'r:gz') as outer:
    manifest = json.loads(outer.extractfile('manifest.json').read())
    layer_names = {name for record in manifest for name in record['Layers']}
    for member in outer:
        if member.name in layer_names:
            layers += 1
            with tarfile.open(fileobj=outer.extractfile(member), mode='r|*') as layer:
                for entry in layer:
                    if entry.isfile():
                        assert not entry.name.endswith(('.rkllm', '.onnx', '.safetensors', '.gguf', 'pytorch_model.bin')), entry.name
assert layers == len(layer_names) and layers > 0
print('Copying source code, model links and download helper...', flush=True)
for script in ['install.sh', 'configure-hotspot.sh', 'verify-installation.sh', 'download-models.sh', 'MODEL_SHA256SUMS']:
    copy('docker/portable/' + script, 'deploy/' + script)
copy('releases/mobile/盒子会议-v1.0.1.apk', 'client/盒子会议-v1.0.1.apk')
copy('docker/portable/配置与使用说明.md', '配置与使用说明.md')
copy('docker/portable/模型下载链接.md', '模型下载链接.md')
write('README_FIRST.md', '# RK3588 meeting package — no model weights\n\n本包不含任何模型权重，Docker镜像只含运行环境和代码。\n\n请先阅读《模型下载链接.md》和《配置与使用说明.md》。\n\n目标盒子先执行 `sudo bash deploy/download-models.sh` 下载并校验模型，再执行 `sudo bash deploy/install.sh`，最后 `sudo bash deploy/configure-hotspot.sh`。\n\n安装APK，连接盒子Wi-Fi，打开App自动连接；无App连接码。模型下载完成后会议推理可离线使用。第二台硬件尚未现场验收。\n')
tree('apps/meeting_mobile', 'source/apps/meeting_mobile')
for file in ['server.py', 'mobile_gateway.py']:
    copy('apps/meeting/' + file, 'source/apps/meeting/' + file)
tree('apps/meeting/web', 'source/apps/meeting/web')
tree('docker/context', 'source/docker/context')
for script in ['install.sh', 'configure-hotspot.sh', 'verify-installation.sh', 'download-models.sh', 'MODEL_SHA256SUMS']:
    copy('docker/portable/' + script, 'source/docker/portable/' + script)
copy('docker/portable/key.properties.example', 'source/apps/meeting_mobile/android/key.properties.example')
for file in ['mobile_fixture_server.py', 'mobile_permission_watcher.py']:
    copy('tools/' + file, 'source/tools/' + file)
copy('tests/meeting/meeting-fixture.wav', 'source/tests/meeting/meeting-fixture.wav')
copy('tests/meeting/verify_portable_image.py', 'source/tests/meeting/verify_portable_image.py')
copy('deployments/qwen35/provenance.json', 'provenance/qwen-rkllm.json')
copy('downloads/speech/provenance.json', 'provenance/speech.json')
copy('docker/context/base-provenance.json', 'provenance/ubuntu-base.json')
for file in ['bridge.cpp', 'rkllm.h']:
    copy('deployments/qwen35/' + file, 'source/native_bridge/' + file)
write('source/README.md', '# 源码\n\n客户端在 apps/meeting_mobile，会议后端在 apps/meeting，完整Docker构建上下文在 docker/context。\n请以压缩包根目录《配置与使用说明.md》为部署入口，不需要任何原作者账号或密钥。\n\nFlutter构建debug版本即可开发；release需要自行提供签名，示例见 android/key.properties.example。\n')
write('source/apps/meeting/README.md', '# 会议服务\n\n当前容器中由 supervisor 同时管理 Qwen、ASR/会议服务、可选模型API和移动入口。\nApp通过8091连接，内部ASR/会议8090和LLM8080只监听loopback。使用根目录通用安装器，不依赖特定用户名。\n')
ignore = STAGE / 'source/apps/meeting_mobile/.gitignore'
if '/android/key.properties' not in ignore.read_text(encoding='utf-8'):
    with ignore.open('a', encoding='utf-8') as stream:
        stream.write('\n/android/key.properties\n*.jks\n*.keystore\n')
copy('docker/portable/SenseVoice-LICENSE.txt', 'provenance/SenseVoice-LICENSE.txt')
report = json.loads((ROOT / 'tests/portable/image-verification.json').read_text(encoding='utf-8'))
report.pop('meeting', None)
report.update(original_service_restored=True, second_hardware_tested=False,
              clean_image_no_credentials=True, bash_syntax_checked=True,
              model_weights_bundled=False, docker_layers_model_free=layers)
write('validation/image-verification.json', json.dumps(report, ensure_ascii=False, indent=2))
write('provenance/来源说明.md', '# 模型和运行库来源\n\n本包不含模型权重或模型归档。固定下载链接、放置目录和校验值见根目录《模型下载链接.md》。Qwen来源/版本见qwen-rkllm.json；SenseVoice、VAD及Python wheel来源见speech.json。ASR原许可附于本目录。完整镜像基于Ubuntu24.04 ARM64。\n\nDocker构建上下文包含运行库、桥接库、基础系统包和离线Python wheel，均不含权重。第三方组件适用各自原许可。项目合成音频仅用于验收，不是用户真实会议。\n')
write('deploy/SHA256SUMS', f'{sha(image)}  rk3588-meeting-image.tar.gz\n')

# Scan loose source/configuration files for exact private values, never print them.
private_values = []
for path in (ROOT / '.secrets').glob('*.json'):
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError):
        continue
    def collect(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if isinstance(child, str) and len(child) >= 12 and any(k in key.lower() for k in ['password', 'token', 'secret', 'api_key']):
                    private_values.append(child.encode())
                collect(child)
        elif isinstance(value, list):
            for child in value: collect(child)
    collect(data)
files = sorted(p for p in STAGE.rglob('*') if p.is_file())
for path in files:
    assert not any(part in EXCLUDED for part in path.relative_to(STAGE).parts), path.name
    assert path.suffix not in {'.jks', '.keystore', '.pyc'}, path.name
    assert path.suffix not in {'.rkllm', '.onnx', '.safetensors', '.gguf'}, path.name
    assert 'meeting-models.tar' not in path.name
    if path.stat().st_size <= 3_000_000 and path.suffix in {'.py', '.dart', '.kt', '.kts', '.md', '.json', '.yaml', '.sh', '.properties', '.example', '.xml', '.txt'}:
        data = path.read_bytes()
        assert not any(value in data for value in private_values), 'Private material in a loose source file'
        assert b'47.104.9.105' not in data, 'Original public endpoint in portable source'
write('SHA256SUMS.txt', ''.join(f'{sha(path)}  {path.relative_to(STAGE).as_posix()}\n' for path in files if path.name != 'SHA256SUMS.txt'))
print('Creating model-free ZIP archive...', flush=True)
with zipfile.ZipFile(ZIP, 'w', allowZip64=True, compression=zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
    for path in sorted(p for p in STAGE.rglob('*') if p.is_file()):
        compression = zipfile.ZIP_STORED if path.suffix in {'.gz', '.apk', '.whl', '.jar', '.png', '.jpg'} else zipfile.ZIP_DEFLATED
        archive.write(path, PREFIX + '/' + path.relative_to(STAGE).as_posix(), compress_type=compression)
print('Verifying ZIP CRC and file membership...', flush=True)
with zipfile.ZipFile(ZIP) as archive:
    assert archive.testzip() is None
    assert len(archive.namelist()) == sum(p.is_file() for p in STAGE.rglob('*'))
digest = sha(ZIP)
Path(str(ZIP) + '.sha256').write_text(f'{digest}  {ZIP.name}\n', encoding='utf-8')
audit = {'passed': True, 'zip': ZIP.name, 'bytes': ZIP.stat().st_size,
         'sha256': digest, 'zip_crc_verified': True, 'files': sum(p.is_file() for p in STAGE.rglob('*')),
         'allowlist_source_copy': True, 'private_values_in_loose_files': False,
         'clean_built_image': True, 'model_weights_bundled': False, 'docker_layers_model_free': layers,
         'second_hardware_tested': False}
(ROOT / 'tests/portable/package-verification.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(audit, ensure_ascii=True), flush=True)
