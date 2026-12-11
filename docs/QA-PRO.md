# 专业工作台验收

以三张参考图分别实现小说创作、智能体协作和有声书制作；保留可独立使用的音频装订。验证用原创示例、程序合成的背景声和临时工程目录，不使用私有文稿、用户凭据或付费接口。

| 路径 | 验证内容 |
| --- | --- |
| 文稿创作 | 文件导入、拆章、按章编辑时相邻正文和配音独立、专注与字号、辅助建议预览、采纳、保存。 |
| 智能体协作 | 本机兼容服务验证完整流水线、七种角色的独立请求、结果浏览、手动采纳、TXT、模型设置和保存重开。选三个角色实测三次调用、峰值并发二；调用数以实际选择为准。 |
| 有声书制作 | 离线 Flite 生成实际 PCM、波形与试听、音色及片段效果、两条背景轨上传、静音/混音、缓存和重开。 |
| 导出 | FFprobe 验证 M4B 的真实章节标题和 MP3 音频流；实际 WAV 验证录音顺序、追加/合成时长。 |
| 通用 | 版本恢复、章节跳转、命令搜索、项目档案、切换项目结果隔离及 390/768/1024 宽度无页面横向溢出。 |

## 复跑

本次 34 项自动化测试通过；分别复跑原有主流程、专业工作台、文稿、协作和音频验收。

~~~
python3 -m unittest discover -s tests -v
python3 artifacts/ui/verify_browser.py /tmp/studio-legacy-check
python3 artifacts/ui/verify_pro.py
python3 artifacts/ui/verify_author.py
python3 artifacts/ui/verify_collaboration.py
python3 artifacts/ui/verify_sound.py
python3 artifacts/ui/capture_pro.py /tmp/studio-screens
~~~

浏览器脚本需要 Python Playwright、Chromium、FFmpeg/FFprobe（含 Flite，若测试 MP3 须包含 libmp3lame）。如需指定 Chromium 路径，可设 BROWSER_BIN。README 里的截图是实际 Chromium 画面，未用概念图替代，生产截图以英文离线 TTS 演示。

## 边界

这里验证的是桌面浏览器上的本地应用和窄屏布局，不是 macOS 原生签名包、Windows 实机或实际手机播放器。语言模型验收使用本地模拟服务，验证请求、界面与结果流转，不代表某个外部模型的质量。时间线用于按稿分段选听、实测波形与音轨混音，不是可任意拖剪的通用 DAW；片段试听单独播放所选句，整章可用「试听混音」听合成结果。

## 新手路径复验

从全新的 Chromium 用户资料开始，不预置项目，不使用开发者接口写入测试数据。走文件选择器、可见按钮、试听控件和浏览器下载。

- 现成小说：首屏点「导入小说」，立即出现章节预览；选「整理成配音脚本」后，侧栏出现章节。进入音频工作台，选择声线、试听单句和整章混音，再渲染与下载。FFprobe 检查成品确实含两章。
- 手机宽度上的录音装订：不经过创作、注册或模型配置，选择已有两份录音，调整顺序后下载；FFprobe 检查章序与界面一致。
- 失败与恢复：空工程进入音频工作台有操作提示；未配置写作服务时拒绝运行并给出配置说明；Flite 遇到中文时给出可用声线提示。用新的浏览器资料可从项目列表恢复已保存的工程；当前任务列表仍跟随原浏览器资料，应下载成品自行保留。

复跑：`python3 artifacts/ui/verify_first_run.py /tmp/studio-first-run`。音频验收使用英语 Flite 及本地生成的 WAV；未在这轮测试普通话实音或物理手机。
