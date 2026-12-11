# 1.0 验收记录

环境：Linux、Python 3.12、Chromium、FFmpeg/FFprobe。全部输入使用原创短文和合成测试数据；测试没有调用付费模型或上传真实稿件。

- Python：`python3 -m unittest discover -s tests -v`，覆盖导入与校验、独立创作和完整流程、模型中断返回已完成内容、角色建议约束、真实语音合成、音频装订、章节元数据、本机项目与恢复。
- 浏览器：`python3 artifacts/ui/verify_browser.py /tmp/audiobook-screenshots`。依赖 Playwright、Chromium 和带 Flite 的 FFmpeg。实际点击文稿导入、拆章、历史版本恢复、独立写作、角色建议、逐段配声和试听、M4B 下载、仅录音装订并下载 WAV、重新打开以及写作到导出的完整流程。模型部分连接本机测试服务；语音和导出用实际本机引擎。四个工作区分别在桌面与 390 px 窄屏留图。
- 单独验证：中文 eSpeak NG 用不同普通话声线生成有声书，FFprobe 确认 AAC 和两章；跨进程重新运行时复用此前完成的语音片段。浏览器中人为延迟拆章与保存响应，确认不会把结果覆盖到另一份文稿或错误项目。
- 打包：验证 Python wheel 包含本地网页资源，默认无需联网下载 Python 运行时依赖。

没有验证 macOS 签名安装包、Windows 实机、手机播放器兼容性、鲸汐 MLX 或真实商业模型输出质量。1.0 提供本地网页界面及可配置接口，不把未经验证的运行环境标为已通过。
