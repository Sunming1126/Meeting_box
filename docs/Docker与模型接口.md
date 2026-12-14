# Docker 与模型接口

2026-11-27 更新：朋友/新盒子部署请使用 `releases/RK3588_会议部署包_无模型_20261127.zip`，约612MB，内含不含权重的镜像1.1、APK1.0.1、源码及通用安装/热点脚本。按用户要求删除本次原含模型ZIP，权重改为固定下载链接及下载/校验脚本，见 `docker/portable/模型下载链接.md`；部署见 `docker/portable/配置与使用说明.md`。新镜像已将无需App认证的8091入口整合进容器；旧releases根目录的1.0包缺少移动入口，属于历史版本。当前原盒子仍保留原容器+宿主机移动入口，已有公网认证与隧道配置不随朋友包迁移。下文公网与1.0部署记录仅描述原盒子历史环境。

## 当前盒子

插电开机后，连接已保存的Wi-Fi（或网线），会自动启动会议服务、NPU语言模型、语音转写、远程桌面与公网隧道。无需USB和电脑常开；热点必须开启且能联网。容器故障自动重启，手动 docker stop 后不会自动启动，恢复用 docker start rk3588-meeting。

网页：https://47.104.9.105/ 。账户 meeting，密码保存在项目 .secrets/public-access.json，遵循最新用户修改。

公网SSH：双击根目录“公网SSH连接盒子.cmd”。通过服务器22端口中转，最终登录盒子sinz。密钥 .secrets/box_ssh 必须保密。用户确认使用22端口中转；22222仅监听服务器loopback，无需安全组新增端口。独立盒子sshd监听本地2223，只允许密钥认证。

## OpenAI兼容接口

- base_url: https://47.104.9.105/v1
- api_key: 从项目 .secrets/api_key 读取（与网页密码不同）。
- LLM model: qwen3.5-2b；ASR model: sensevoice-small。
- 局域网 base_url: http://盒子当前IP:8100/v1。跨不可信网络请使用公网HTTPS入口。

```python
from pathlib import Path
from openai import OpenAI
client = OpenAI(base_url="https://47.104.9.105/v1",
                api_key=Path(".secrets/api_key").read_text().strip())
with open("meeting.wav", "rb") as f:
    text = client.audio.transcriptions.create(model="sensevoice-small", file=f)
result = client.chat.completions.create(
    model="qwen3.5-2b",
    messages=[{"role":"user", "content":"总结会议：" + text.text}],
    max_tokens=600, temperature=0)
print(result.choices[0].message.content)
```

长会议不能把完整转写直接塞入2K上下文；网页版已做分段与分层总结，自己调用API需同样处理。语言接口支持纯文本system/user/assistant及SSE stream=True；没有工具调用、图像输入、Responses API或结构化输出保证。ASR支持json/text/verbose_json返回，不支持说话人识别、实时流式协议或prompt定制。默认中文识别。上传上限25MiB，解码后最长10分钟，长录音需客户端分段。繁忙时返回429；音频只在临时目录解码，完成后删除。

## 迁移到另一台盒子

目标：RK3588、ARM64 Linux、可用Rockchip NPU驱动及/dev/dri，建议8GB内存。当前实际验证驱动0.9.8、RKLLM1.3.1。不是通用x86/Android镜像。需先安装Docker Engine；如遇nft不兼容，检查是否需要iptables-legacy，勿盲目改其他机器防火墙。

把releases中的镜像压缩包、模型tar、SHA256SUMS和install.sh放进同一目录，执行 sudo bash install.sh。默认安装到/opt/rk3588-meeting；每台机器自动生成独立API Key，保存在该目录secrets/api_key。镜像和模型无需在线下载；安装Docker本身另计。

宿主网络模式，NPU仅映射/dev/dri，未使用privileged。8100有API Key认证，8090网页及8080内部LLM仅监听loopback。网页远程使用需自行配置可信HTTPS及访问认证。本机服务器隧道、私钥和会议记录不随包复制；多个盒子不能共用同一转发端口。需要公网接入时为每台机器单独分配端口/身份。

安装器不会覆盖已有同名容器。模型是只读挂载，data保存会议JSON；镜像升级不删除data。迁移包不含历史会议与任何登录凭据。

## 维护与回退

查看状态：docker ps；查看日志：docker logs --tail 100 rk3588-meeting。
当前旧部署完整保留。若需回退：先 docker stop rk3588-meeting，再 systemctl enable --now rk3588-meeting rk3588-qwen35。不要同时运行两套模型。旧服务没有新的公开API，应一并撤销公网/v1路由再使用旧版。

构建源码：docker/context，镜像固定导出供离线使用；重新构建时Ubuntu软件仓库版本可能变化。NPU驱动不包含在镜像内。

## 验收记录

本机实际重启后网页、NPU推理、noVNC和公网SSH均自动恢复，7条会议JSON保留。官方OpenAI SDK已实测模型列表、音频转写、普通聊天和流式聊天。验证文件在tests/meeting。离线包约3.46GiB，建议至少12GB空闲空间；已校验传输后的SHA256，尚未在第二台硬件实测。
