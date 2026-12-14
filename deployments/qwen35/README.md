# Qwen3.5-2B RK3588 本地部署

部署日期：2026-11-19。已通过中文对话、多轮记忆、流式输出和实际 NPU 负载验证。

## 使用

- 盒子插电并通过 USB 连接电脑，双击上一级的 `一键启动盒子.cmd`，自动启动远程桌面和模型服务、建立 USB 转发并打开两个页面。
- 盒子自身浏览器访问 http://127.0.0.1:8080/ ，或打开应用菜单中的 Qwen 本地聊天入口。
- 模型和远程桌面的开机启动已取消，改为一键脚本手动启动。脚本等待 USB 连接最多 120 秒，等待模型就绪最多 180 秒；重复运行不会重启已运行的服务。保留 `Start-RK3588.ps1` 和入口脚本在同一目录。
- 当前为文字对话版，上下文为 2048 token，默认关闭深度思考。刷新页面清空当前对话。
- 服务只监听盒子本机地址，电脑通过 USB 转发访问。

## 空间与实测

- 模型文件：2,979,493,564 字节（2.98 GB / 2.77 GiB）。
- 盒子部署目录：约 2.99 GB（2.78 GiB）；完成时磁盘剩余约 14 GiB。建议预留 4–5 GB。
- 运行服务内存约 2.4 GB，随上下文和请求变化。
- 一次中文短提示测试：输入 27 token、输出 71 token，首个 token 1.82 秒，生成速度 8.86 token/秒；不代表所有问题的速度。
- 45 秒采样中三个 NPU 核心的峰值负载分别为 73%、83%、83%。原始记录见 npu-validation.json，回答及速度见 smoke-test-results.json。
- 当前未安装视觉编码器；对应视觉文件另需约 0.70 GB，图片功能还需要相应程序适配。
- Windows 部署目录保留了一份约 3 GB 的模型备份，独立于盒子的空间占用。

## 来源

- 模型：https://huggingface.co/t-firefly/qwen3.5-2b-rkllm-rk3588
- 修订：5d549dda8fb76e35b0b07ae243ef932b20b81708
- 文件：qwen3.5-2b_w8a8_rk3588.rkllm（W8A8）
- SHA256：db51bb3bf432441c9efa21c34d5431a8b32c8d7eea59d28d5ebeef71c65b18ff
- PC 和盒子上的模型均已校验哈希。
- 官方运行库：https://github.com/airockchip/rknn-llm ，RKLLM 1.3.1；模型转换工具 1.3.0；盒子原有 NPU 驱动 0.9.8。

## 管理与接口

盒子目录：`/home/sinz/rkllm-qwen35`。

在盒子终端管理服务（可能需要输入系统密码）：

```sh
sudo systemctl status rk3588-qwen35.service
sudo systemctl stop rk3588-qwen35.service
sudo systemctl start rk3588-qwen35.service
sudo journalctl -u rk3588-qwen35.service -n 50 --no-pager
```

电脑 API 基础地址：`http://127.0.0.1:8088/v1`；模型名：`qwen3.5-2b`。实现文字聊天所需的 `/models` 和 `/chat/completions`（支持流式），并非完整 OpenAI API。一次处理一个生成请求；`/health` 可检查状态。
