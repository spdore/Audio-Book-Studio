# Audio Book Studio 1.0

面向小说和有声书创作者的本地工作台。可以从故事构思开始，也可以导入自己有权使用的小说，仅拆章节、配音或朗读。已有录音也能直接组装成有声书，不用走创作或合成流程。

## 界面预览

这是验收时在 Chromium 里实际运行的界面，使用原创测试文本，不是设计稿。手机上点「窄屏」可直接看 390 像素宽的截图。

![角色与配音工作区：逐段编辑、角色声线、试听和导出](docs/screenshots/03-casting-desktop.webp)

| 工作区 | 可以做什么 | 浏览器截图 |
| --- | --- | --- |
| 文稿与章节 | 导入 TXT、Markdown、EPUB，保留原文，独立拆章或统一旁白 | [桌面](docs/screenshots/01-manuscript-desktop.webp) · [窄屏](docs/screenshots/01-scripts-mobile.webp) |
| 创作与审稿 | 大纲、审大纲、正文、审稿和修订；各环节可以选不同模型 | [桌面](docs/screenshots/02-writing-desktop.webp) · [窄屏](docs/screenshots/02-writer-mobile.webp) |
| 角色与配音 | 角色声线、逐段覆盖、试听、生成全书和续做 | [桌面](docs/screenshots/03-casting-desktop.webp) · [窄屏](docs/screenshots/03-cast-mobile.webp) |
| 音频装订 | 导入已有录音，调整章序，直接导出 M4B 或 WAV | [桌面](docs/screenshots/04-bindery-desktop.webp) · [窄屏](docs/screenshots/04-mix-mobile.webp) |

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
    G --> H[带章节的 M4B 或 WAV]
```

- **界面**：原生 HTML、CSS 和 JavaScript，通过本机浏览器访问；没有前端构建步骤。
- **本地后端**：Python HTTP 服务只监听 `127.0.0.1`。项目原文、写作产物、角色分配和版本存到本地 JSON；成品音频单独保存。
- **创作与标注**：可配置的兼容 Chat Completions 服务。未配置不会调用外部模型；已有小说可以完全跳过创作服务。
- **语音与装订**：从 eSpeak NG、macOS 系统语音、Flite 或配置的 TTS 服务取声音；片段按文本、声线和引擎配置缓存，FFmpeg 负责 M4B 封装。现成录音可直接进入装订模块。

见 [1.0 验收记录](docs/QA-1.0.md)。已验证 Linux 本地操作、离线中英文合成和浏览器全流程；尚未验证 Mac 签名包、Windows 实机和手机播放器。手机可以查看本 README 的截图；这不代表已发布手机版。

## 启动

需要 Python 3.11+。音频导出需要 `ffmpeg` 和 `ffprobe` 在 PATH 内。macOS 可先用系统自带 `say`；其他系统可安装 eSpeak NG，或使用包含 Flite 滤镜的 FFmpeg（Flite 只作为英语离线声线）。

```sh
python3 -m studio
```

打开 <http://127.0.0.1:8765>。Windows 通常使用 `py -3 -m studio`。服务仅监听本机；关闭终端即可关闭。默认工作数据在用户目录的 `.audiobook-studio`，可以通过 `--data` 指定其他位置。当前以本地浏览器作为界面，不是签名的原生安装包。

## 使用

- **创作**：分别运行大纲、写作、审稿、修订，也可以依次执行；可给各阶段指定不同模型。
- **文字导入**：导入 TXT、Markdown、EPUB 或粘贴原文；独立拆章，校对文本和角色，或者使用单声线。
- **配音**：设定旁白和角色声线，也可以覆盖单个片段。普通小说中的未标明角色的对话可手工指定，或主动请求已配置的写作模型给出建议；不会改原文。试听后生成，可以按原工作数据重新启动配音任务；已完整合成且内容、声线和后端设置未变的片段会复用。
- **导出**：M4B 可带章节；WAV 为连续音频轨。也可以跳过生成，上传现成音频后手工组装。单音频上传上限 26 MiB，较长录音可先分章。
- **数据**：本地项目含原文、写作产物、角色与片段；最多保留 10 次不同的历史版本，可恢复或导出项目 JSON。不会自动上传文件。只有主动运行已配置的 AI 功能时，那个功能的输入才会发给它的服务商。不要把小说、录音、密钥或工作数据提交到本仓库。

## 配置可选服务

模型需要你自行配置；没有默认外部服务或订阅。完整创作流程按篇幅默认发 6、12 或 21 次请求；希望逐步检查输出或控制费用，可改为逐步运行。可以保存不含密钥的项目示例，实际密钥仅通过环境变量提供。

| 目的 | 环境变量 |
| --- | --- |
| 创作 OpenAI-compatible API | `STORY_BASE_URL`（一般止于 `/v1`）、`STORY_MODEL`、`STORY_API_KEY`（服务需要时） |
| 语音后端 | `AUDIOBOOK_TTS_PROVIDER`（`auto`、`espeak`、`say`、`flite`、`openai`） |
| 外部 TTS | 将语音后端设为 `openai`，并配置 `AUDIOBOOK_TTS_BASE_URL`、`AUDIOBOOK_TTS_MODEL`、`AUDIOBOOK_TTS_API_KEY` |

离线中文需要本机已安装支持中文的系统声线或 eSpeak 声线。OpenAI-compatible 接口也可以指向已运行的本地服务。云端付费服务和原生鲸汐 MLX 音频引擎不会随本版本自动启用。

## 验证

```sh
python3 -m unittest discover -s tests -v
```

可选的浏览器验收脚本位于 `artifacts/ui/verify_browser.py`，需要 Python Playwright、Chromium、FFmpeg/FFprobe 和 FFmpeg 的 Flite 滤镜。测试只连接本机模拟写作服务。设置 `BROWSER_BIN` 可指定本地 Chromium。

缺少可用的离线合成器或 FFmpeg 时，依赖它们的实音测试会显示跳过，而不会伪装成合成通过。示例内容使用原创短句。

## 许可

本仓库原创代码使用 MIT License。该许可不覆盖你导入的书籍、录音、声音身份或另行安装的第三方软件。仅使用你有权使用的文本和声线。
