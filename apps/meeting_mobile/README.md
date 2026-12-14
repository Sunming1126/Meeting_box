# 盒子会议 Flutter 客户端

局域网离线会议客户端：首页／会议／我的统一入口，支持手机本地记录、SenseVoice 分段转写、盒子总结，以及既有多人协作。手机语音模型随 APK 内置；iOS 原生采音适配尚未完成。

当前正式包：`releases/mobile/v1.6.0/盒子会议-v1.6.0-arm64.apk`。完整使用及实际验收范围见项目 `docs/mobile-ui-reference-20261206/实施与验收.md`。

后续正式发布只构建 ARM64：

```powershell
flutter pub get
flutter analyze
flutter test
flutter build apk --release --target-platform android-arm64 --split-per-abi
```

或在项目根目录运行 `tools/build_mobile_arm64.ps1`。源码清理后首次构建需先在根目录运行 `python tools/prepare_mobile_asr_assets.py --download` 准备内置语音模型。`build` 和 `.dart_tool` 为可重建缓存。

签名保存在本机私有配置；不要提交或分发 `.secrets`、`android/key.properties`。更换签名无法直接覆盖原 App。模拟器调试按需要临时构建，不默认发布 ARM32 或 x86_64 安装包。
