# Android 第三方组件

本项目自身代码沿用根仓库的 MIT 许可。外部组件遵循各自许可。

- [Shizuku API](https://github.com/RikkaApps/Shizuku-API) 13.1.5，包含 api、provider、shared 和 aidl，采用 [MIT 许可](licenses/Shizuku-API.txt)。Shizuku 管理器需另行安装，未随本包分发。
- FFmpegKit Android 16KB 6.0.0，坐标 `com.moizhassan.ffmpeg:ffmpeg-kit-16kb:6.0.0`。[Maven 构件](https://central.sonatype.com/artifact/com.moizhassan.ffmpeg/ffmpeg-kit-16kb/6.0.0)声明 LGPL-3.0。[构建项目](https://github.com/moizhassankh/ffmpeg-kit-android-16KB) · [FFmpegKit](https://github.com/arthenica/ffmpeg-kit) · [FFmpeg](https://ffmpeg.org/)。原始库以独立动态库形式装入 APK。可在构建脚本或 Gradle 中替换兼容版本后重新构建。
- smart-exception-java 和 smart-exception-common 0.2.1，BSD 3-Clause。[上游仓库](https://github.com/tanersener/smart-exception)。
- ZXing Core 3.5.3 用于在本机生成登录二维码，坐标 `com.google.zxing:core:3.5.3`。[ZXing 项目](https://github.com/zxing/zxing) · [Apache License 2.0](licenses/Apache-2.0.txt)。
- [极验 Android SDK](https://docs.geetest.com/sensebot/deploy/client/android) 4.4.2.1，坐标 `com.geetest.sensebot:sensebot:4.4.2.1`，提供人机验证。Maven 构件声明 [Apache License 2.0](licenses/Apache-2.0.txt)。SDK 包含验证弹窗及其资源。
- [OkHttp](https://github.com/square/okhttp) 3.14.9 与 [Okio](https://github.com/square/okio) 1.17.5，Copyright Square, Inc.，[Apache License 2.0](licenses/Apache-2.0.txt)。用于极验 SDK 的网络依赖。
- 构建工具使用 Google Android SDK 和 R8 8.5.35，不随源码包分发构建工具。
- 当前包供本地测试。正式分发前需核对所用二进制的实际编译选项、对应源码和许可材料。
