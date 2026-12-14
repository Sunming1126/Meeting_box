# 会议模型接口使用说明

## 文字模型

- Base URL：`https://47.104.9.105/v1`
- 请求地址：`POST https://47.104.9.105/v1/chat/completions`
- API Key：向负责人获取（保存在项目 `.secrets/api_key`，不入库）。
- 模型：`qwen3.5-2b`
- 协议：OpenAI Chat Completions

请求头：

```http
Authorization: Bearer 上面的API_Key
Content-Type: application/json
```

输入格式（修改 content 即可）：

```json
{
  "model": "qwen3.5-2b",
  "messages": [
    {"role": "user", "content": "请总结会议：张伟负责录音页面，周五完成；李明负责语音转文字，下周一测试。"}
  ],
  "max_tokens": 300,
  "temperature": 0
}
```

回答读取返回 JSON 中的 `choices[0].message.content`。当前上下文为2048 token，长材料需分段提交。

## 语音转文字

- 请求地址：`POST https://47.104.9.105/v1/audio/transcriptions`
- API Key：同上，使用相同 Authorization 请求头。
- 输入类型：`multipart/form-data`（由客户端自动生成 Content-Type 和 boundary）。

| 字段 | 内容 |
|---|---|
| model | sensevoice-small |
| file | 音频文件本身 |
| response_format | json |

返回格式：`{"text":"转写文字"}`。单次上传不超过25MiB、10分钟。

## meeting 网页

打开 https://47.104.9.105/ ，用户名 `meeting`，登录密码向负责人获取（与API Key不同）。登录后可录音或导入音频，转写完成后点击“生成纪要”。

盒子需保持开机联网。API Key 与网页密码均不写入本仓库，仅供获授权同事向负责人获取。
