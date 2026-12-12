# 有声工坊 · Audio Book Studio 1.1

面向小说和有声书创作者的本地工作台。可以从故事构思开始，也可以导入自己有权使用的小说，仅拆章节、配音或朗读。已有录音也能直接组装成有声书，不用走创作或合成流程。

> **桌面版待验收（仅源码）**：已在 Linux 编译 Tauri 宿主并验证本地引擎与音频导出。macOS `.dmg` 和 Windows 安装程序尚未在对应系统构建、安装和验收，暂未发布正式安装包。下方界面截图来自 Chromium，不是 Mac / Windows 安装验收截图。

## 界面预览

三张参考图的桌面布局按 1448 × 1086 对照复刻。下方是软件实拍：协作使用本机测试回包，音频页使用离线中文配音与实测波形。点图放大。

[![有声书制作：配音脚本、声音库、四轨实测波形和片段参数](docs/pro-screens/03-production.webp)](docs/pro-screens/03-production.webp)

| 工作区 | 可以做什么 | 验收截图 |
| --- | --- | --- |
| 小说创作 | 按章节编辑，保留未改章节与独立配音脚本；字号、专注、写作目标；六种 AI 辅助，先预览再应用 | [桌面](docs/pro-screens/01-writing.webp) · [窄屏](docs/pro-screens/01-writing-mobile.webp) |
| 多智能体协作 | 分步运行或完整创作；七位专项角色、当前上下文、历史、结果预览、手动采纳 | [桌面](docs/pro-screens/02-collaboration.webp) · [窄屏](docs/pro-screens/02-collaboration-mobile.webp) |
| 有声书制作 | 角色声线、片段参数与实测波形；旁白、对白、环境音和音乐四轨；离线试听、排队渲染与导出 | [桌面](docs/pro-screens/03-production.webp) · [窄屏](docs/pro-screens/03-production-mobile.webp) |
| 装订与导出 | 用已有录音调整章序，直接输出 M4B、WAV 或 MP3 | [桌面](docs/pro-screens/04-bindery.webp) · [窄屏](docs/pro-screens/04-bindery-mobile.webp) |

侧栏可以切换项目、跳章节、保存世界观、人物设定、大纲、设定库、素材备忘和批注。⌘/Ctrl+K 搜索与跳转，⌘/Ctrl+S 保存。截图中的《雾中回声》、本机模型模拟输出和演示录音仅用于示例。

## 三种用法

1. **只做配音**：导入小说 → 检查章节 → 统一旁白或给角色换声线 → 试听 → 导出。
2. **从零制作**：填写故事构想 → 生成大纲并修改 → 写作、审稿与修订 → 配音 → 导出。可逐步运行，也可直接串起整条流程。
3. **只装订录音**：导入已经录好的音频 → 整理各章顺序和标题 → 直接导出，不调用写作或合成服务。

## 软件架构

```mermaid
flowchart TD
    A[故事构想] --> W[大纲 / 正文 / 审稿 / 修订]
    B[导入小说或粘贴原文] --> C[拆章节与标记角色]
    W --> C
    C --> D[选旁白与角色声线 / 逐段试听]
    D --> E[合成队列与片段缓存]
    F[已有章节录音] --> G[音频装订与章节元数据]
    E --> G
    G --> H[分章 M4B / WAV / MP3]
```

- **界面**：原生 HTML、CSS 和 JavaScript，桌面版在系统 WebView 中呈现，开发模式也可通过本机浏览器访问；没有前端构建步骤。
- **本地后端**：Python HTTP 服务只监听 `127.0.0.1`。项目原文、写作产物、协作记录、档案、音轨设置和版本存到本地 JSON；成品音频单独保存。
- **创作与标注**：可配置的兼容 Chat Completions 服务。未配置不会调用外部模型；已有小说可以完全跳过创作服务。
- **语音与装订**：从 eSpeak NG、macOS 系统语音、Flite 或配置的 TTS 服务取声音；片段按文本、声线和引擎配置缓存，FFmpeg 负责声轨混合、音频编码及 M4B 章节封装。现成录音可直接进入装订模块。

见 [专业工作台验收记录](docs/QA-PRO.md)。该记录使用 Chromium，不代表原生桌面安装验收。窄屏验收不等于物理手机播放器验收。

## macOS 与 Windows 桌面版

[桌面构建与验证](desktop/README.md)。Tauri 提供原生应用窗口，界面在系统 WebView 中呈现；窗口负责启动和关闭自带的本机工作引擎，不会打开默认浏览器。已有工程可先保存或导出 JSON，再在桌面版打开。Qwen 权重仍单独下载，不放进 GitHub 或安装包。

## 浏览器开发模式（保留）

需要 Python 3.11+。音频导出需要 `ffmpeg` 和 `ffprobe` 在 PATH 内。macOS 可先用系统自带 `say`；其他系统可安装 eSpeak NG，或使用包含 Flite 滤镜的 FFmpeg（Flite 只作为英语离线声线）。

```sh
python3 -m studio
```

打开 <http://127.0.0.1:8765>。Windows 通常使用 `py -3 -m studio`。服务仅监听本机；关闭终端即可关闭。默认工作数据在用户目录的 `.audiobook-studio`，可以通过 `--data` 指定其他位置。上述命令仅启动浏览器开发模式。

### 推荐中文配音：Qwen3-TTS 0.6B

[Qwen3-TTS 0.6B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) 支持 Serena、Vivian、Dylan 三套本地声线。首次安装依赖并下载权重后，合成读取本机权重，不需要 API 密钥；启动 Qwen3 时关闭 ONNX Runtime 和 Hugging Face 遥测。不包含写作模型。模型与语音解码器共约 2.5 GB，不随仓库分发。

以下是在 Linux 或 macOS 上的配置方式。Qwen3 测试环境使用 Python 3.12；Linux CPU 环境建议先安装 CPU 版 PyTorch 和 TorchAudio，避免下载 CUDA 依赖（见 [PyTorch 安装选择器](https://pytorch.org/get-started/locally/)）。

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install '.[qwen3]'
export AUDIOBOOK_QWEN3_MODEL_DIR="$HOME/.audiobook-studio/models/qwen3-tts-0.6b-customvoice"
hf download Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice \
  --revision 85e237c12c027371202489a0ec509ded67b5e4b5 \
  --local-dir "$AUDIOBOOK_QWEN3_MODEL_DIR"
AUDIOBOOK_TTS_PROVIDER=qwen3 python -m studio
```

启动后在「音频工作台 → 声音角色库」选音色。旁白默认 Serena。旧工程如果指定了其他引擎的声线，需要换成 Qwen3 声线，或用 `auto` 保留旧声线；模型目录已配置时，`auto` 会让未指定声线的中文优先使用 Qwen3。只装订录音不用安装模型。

### 界面语言与字体

打开「语言与外观」，可选择跟随系统、简体中文或 English。更改界面语言不会翻译原稿、项目名、AI 输出或改变配音语言。设置只保存在当前浏览器。

界面优先使用已安装的 HarmonyOS Sans；也可手动选择随软件提供的 Google Noto Sans SC 界面子集。字体在本机加载，不走第三方 CDN。见[字体安装与许可](docs/FONTS.md)。

## 使用

- **创作**：分别运行大纲、写作、审稿、修订，也可以依次执行；可给各阶段指定不同模型。七个专项角色可单独运行，也可选组并行（同一组最多同时运行两项，运行前显示调用次数）。事实核验只对照提供的资料，不会自行联网。
- **文字导入**：导入 TXT、Markdown、EPUB 或粘贴原文；独立拆章，校对文本和角色，或者使用单声线。
- **配音**：设定旁白和角色声线，也可以覆盖单个片段。普通小说中的未标明角色的对话可手工指定，或主动请求已配置的写作模型给出建议；不会改原文。试听后生成，可以按原工作数据重新启动配音任务；已完整合成且内容、声线和后端设置未变的片段会复用。
- **导出**：M4B 可带章节；WAV 和 320 kbps MP3 输出连续单轨音频。音频工作台可以循环混入环境音和音乐，设置静音、独奏与增益；可单独试听片段，也可用「试听混音」生成含背景轨的本章试听。也可以跳过生成，上传现成音频后手工组装。单音频上传上限 26 MiB，较长录音可先分章。引用的录音素材与本机项目一起使用，不包含在工程 JSON。
- **数据**：本地项目含原文、写作产物、角色与片段；最多保留 10 次不同的历史版本，可恢复或导出项目 JSON。制作后可从同一台电脑、同一数据目录的另一个浏览器打开已保存项目，找回归属于该项目的任务及下载链接。项目/导出不是云同步；旧版没有项目编号的任务仍可在「装订与导出 → 查看未归类的旧任务」找到，不会自动归到某本书。不会自动上传文件。只有主动运行已配置的 AI 功能时，那个功能的输入才会发给它的服务商。不要把小说、录音、密钥或工作数据提交到本仓库。

## 配置可选服务

打开顶栏「模型设置」，填写兼容 Chat Completions 服务的地址、模型名称和所需的 API 密钥。保存只修改本机设置，不会调用模型；另行点「测试连接」才发送一条固定测试消息，不包含当前小说。服务商可能对这次请求计费。远程服务必须使用 HTTPS，并填写 API 密钥；本机服务可使用 HTTP，密钥可留空。

密钥保存在本机服务的数据目录中，不写进浏览器存储、工程 JSON 或导出。界面配置优先于环境变量，清除界面配置后才回退到整组环境变量，避免把一个服务的密钥发给另一个服务。没有默认外部服务或订阅。写作和选角共用这套设置；语音合成仍单独配置。完整创作流程按篇幅默认发 6、12 或 21 次请求，可按需分步运行。

| 目的 | 环境变量 |
| --- | --- |
| 创作兼容服务（不用界面配置时） | `STORY_BASE_URL`（一般止于 `/v1`）、`STORY_MODEL`、`STORY_API_KEY`（服务需要时） |
| 语音后端 | `AUDIOBOOK_TTS_PROVIDER`（`auto`、`qwen3`、`espeak`、`say`、`flite`、`openai`） |
| 外部 TTS | 将语音后端设为 `openai`，并配置 `AUDIOBOOK_TTS_BASE_URL`、`AUDIOBOOK_TTS_MODEL`、`AUDIOBOOK_TTS_API_KEY` |

离线中文推荐 Qwen3-TTS；没有安装模型时，可使用系统已安装的中文声线。OpenAI-compatible 接口也可以指向已运行的本地服务。云端付费服务和原生鲸汐 MLX 音频引擎不会随本版本自动启用。

## 验证

```sh
python3 -m unittest discover -s tests -v
```

可选的浏览器验收脚本位于 `artifacts/ui/verify_browser.py`，需要 Python Playwright、Chromium、FFmpeg/FFprobe 和 FFmpeg 的 Flite 滤镜。测试只连接本机模拟写作服务。设置 `BROWSER_BIN` 可指定本地 Chromium。

缺少可用的离线合成器或 FFmpeg 时，依赖它们的实音测试会显示跳过，而不会伪装成合成通过。示例内容使用原创短句。

## 许可

本仓库原创代码使用 MIT License。该许可不覆盖你导入的书籍、录音、声音身份或另行安装的第三方软件。仅使用你有权使用的文本和声线。
