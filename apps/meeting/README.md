# 会议服务

板端 `/home/sinz/meeting-app`，服务 `rk3588-meeting.service`，端口127.0.0.1:8090，通过ADB转发供电脑浏览器访问。不开机自启。

语音：SenseVoiceSmall INT8 + Silero VAD，sherpa-onnx 2.0.1、numpy 2.2.6、Python3.12独立环境，CPU两线程。总结：HTTP调用已有RKLLM服务127.0.0.1:8080，Qwen3.5-2B，非思考模式。

网页 AudioWorklet 采音并转为16kHz单声道PCM16，以1秒块顺序上传；服务器按段VAD后解码。分段按停顿或最长约15秒，音频上传不会调用云服务。chunk接口有序号和最近一块哈希去重；丢失响应可重发同一块。异常时网页保留待传队列，用户重试；缓冲超过60块会停止继续采音。关页将失去未传音频。

API：GET /health、GET /api/meetings、GET /api/meetings/{id}；POST /api/meetings 创建；POST /api/meetings/{id}/chunk（X-Sequence、application/octet-stream PCM16）；POST /finish完成；POST /summary提交后台总结。所有写请求同源校验，无跨域开放。当前仅用于本机USB管理，不应直接公开到公网。

`data/*.json`保存转写与纪要，不存原始声音。服务中断只能恢复已保存的文字，不恢复VAD缓冲。摘要分层处理保守1100字节块，适配现有2K上下文，最多六轮；超长/输出截断明确失败，全文仍可导出。生成结果仍需人工核对。

启动：`sudo systemctl start rk3588-qwen35.service rk3588-meeting.service`。
日志：`journalctl -u rk3588-meeting.service -n 50 --no-pager`。

测试见项目根目录 tests/meeting/verification.json。合成音频33.69秒，转写端到端约3.17秒，不代表真实远场多人长会议；用户实际麦克风测试6.504秒接收且总结成功。Windows浏览器自动验证遇工具限制，未宣称所有前端交互已自动覆盖。
