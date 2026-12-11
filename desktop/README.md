# 桌面版 / Desktop

**交付目标是可单独安装的 macOS 与 Windows 应用，不需要打开系统浏览器。** 界面沿用同一套编辑器，在系统 WebView 里运行；这是桌面宿主，不是改写成 SwiftUI / WinUI 控件。安装包里有 Python 工作引擎，用户不必安装 Python 才能打开软件。普通版不含大语言模型、不含 Qwen 权重，也不自动调用任何云端 API。

| 层 | 职责 |
| --- | --- |
| Tauri / Rust | 独立窗口、进程与数据目录管理；启动本地引擎、核对就绪地址、退出时关闭引擎 |
| 系统 WebView | macOS 的 WKWebView，Windows 的 WebView2；呈现创作、协作与配音工作台 |
| studio-engine | 自带 CPython、业务代码、离线 UI、字体与许可证；只监听 127.0.0.1 |
| 本机音频工具 | FFmpeg / FFprobe 负责编码、拼接和导出；可选本地 Qwen 运行时负责中文配音 |

首次启动选择本机空闲端口；之后复用，避免更换 WebView 来源导致草稿和偏好看似丢失。端口被其他程序占用时应报错，不能载入占用者的页面。浏览器版和桌面版使用独立的数据目录，临时草稿不会自动带过去。迁移前先保存并导出项目 JSON；JSON 不含背景音、环境音等素材文件，导入后要重新选这些素材。需要保留旧工程、素材、版本和导出文件时，先备份旧数据目录，再关掉两端，手工将旧目录内容复制到桌面版原本为空的 `library` 目录；不要让两端指向同一份目录运行。

## 在目标系统构建

从仓库根目录运行。需要 Python 3.12、与 Python 架构一致的 stable Rust，以及 [Tauri 平台开发依赖](https://v2.tauri.app/start/prerequisites/)：macOS 使用 Xcode 命令行工具；Windows x64 使用 MSVC C++ Build Tools、Windows SDK 和 WebView2。首次安装编译工具和抓取依赖需要联网，不使用收费 CI 或模型 API。架构不匹配会停止构建，不会把 Linux 可执行文件改名冒充 macOS 或 Windows 程序。

**macOS（Apple Silicon / Intel 分别构建）**

```sh
python3.12 -m venv "$HOME/.venvs/audiobook-build"
. "$HOME/.venvs/audiobook-build/bin/activate"
python -m pip install -r desktop/engine/requirements.txt
cargo install tauri-cli --version 2.9.6 --locked
python desktop/scripts/build_desktop.py
```

**Windows x64（PowerShell，无需修改脚本执行策略）**

```powershell
$venv = Join-Path $env:LOCALAPPDATA "AudiobookBuildVenv"
py -3.12 -m venv $venv
$py = Join-Path $venv "Scripts/python.exe"
& $py -m pip install -r desktop/engine/requirements.txt
cargo install tauri-cli --version 2.9.6 --locked
& $py desktop/scripts/build_desktop.py
```

脚本依次冻结本机引擎、从独立临时目录启动并检查静态资源及项目持久化、构建 Tauri 安装包，并报告实际文件位置。目标制品是 macOS 的 `.dmg`（包含 `.app`）和 Windows 的每用户 NSIS 安装程序 `*-setup.exe`。macOS 没有混用两个架构的二进制或声明 universal。支持检查 `python desktop/scripts/build_desktop.py --show-plan x86_64-pc-windows-msvc` 等命令；**显示计划不构成实际构建。**

## 配音与导出：默认支持什么

- **只写作、拆章、分角色和保存项目：** 不需要 FFmpeg 或模型。编辑自己的文本时，不必配置写作 API。
- **音频导出：** 另装与系统架构匹配的 FFmpeg **以及 FFprobe**；检查 `ffmpeg -version`、`ffprobe -version`。桌面进程从 PATH 查找；macOS 另查 `/opt/homebrew/bin`、`/usr/local/bin`。其他位置可在启动前显式设置 `AUDIOBOOK_FFMPEG_DIR` 为两个程序所在的绝对目录。没有编码器不会影响启动编辑器，但音频导出不可用。Flite 需 FFmpeg 包含该滤镜，主要用于英语验收，不当作高质量中文声线。
- **许可：** 安装包默认不捆绑 FFmpeg 或任何模型。若要随安装包重新分发 FFmpeg，须核对实际构建选项、许可证、第三方库、对应源码等义务；不能套用本项目的 MIT 许可证。[FFmpeg 官方说明](https://ffmpeg.org/legal.html)。
- **Qwen3-TTS 0.6B 中文声线：** 独立小引擎刻意排除了 Torch、Qwen 包和权重。**只下载权重不会启用配音**。按[主 README 的 Qwen 步骤](../README.md#推荐中文配音qwen3-tts-06b)建立自己信任的 Python 3.12 环境、安装本仓库的 `.[qwen3]` 并另外获取固定版本的 [CustomVoice 权重](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice/tree/85e237c12c027371202489a0ec509ded67b5e4b5)。该环境同时安装 `audiobook-desktop-engine`，支持与内置引擎相同的关闭与数据约定。配置 `STUDIO_DESKTOP_ENGINE` 为该可执行文件的**绝对路径**，`AUDIOBOOK_QWEN3_MODEL_DIR` 为本地模型目录，`AUDIOBOOK_TTS_PROVIDER=qwen3`；不要指向不信任的程序。配置后重启桌面应用。桌面引擎在加载语音依赖前即关闭 ONNX Runtime 和 Hugging Face Hub 遥测；这不等同于系统级网络隔离。纯本地推理不需要 Key；固定的模型权重约 2.5 GB，运行库、缓存和可用内存另计。已验证的 Linux 模型结果不能视为苹果芯片或 Windows 的速度保证。

在 macOS 可在同一个终端设置变量并直接启动已安装应用包内部的宿主可执行文件；从 Finder 点开的 App 一般不会继承终端里临时设置的变量。Windows 可在用户环境变量设置中指定三个值，重新启动应用；`STUDIO_DESKTOP_ENGINE` 应指向该 venv 的 `Scripts\audiobook-desktop-engine.exe`。若要恢复内置引擎，删除该覆盖项和 Qwen 专用变量后重新启动。现阶段这是高级本地配置，不是应用内一键下载器。

## 验证和发布边界

1. 可在 Linux 测试**冻结引擎本身**（不代替 macOS/Windows 验收）：
   ```sh
   python -m pip install -r desktop/engine/requirements.txt
   python desktop/scripts/build_engine.py
   python desktop/scripts/verify_engine.py "desktop/src-tauri/binaries/studio-engine-$(python desktop/scripts/build_engine.py --print-target)" --audio
   ```
   `--audio` 要求本机安装带 Flite/AAC 编码器的 FFmpeg 和 FFprobe，实际验证 TXT 导入、拆分、保存、生成 M4B、读取章节标记与时长、引擎退出、同端口重新打开后读取项目。测试只使用合成示例。默认无此参数时测试不要求语音组件。
2. 单独验证嵌入式内容布局可用 `BROWSER_BIN=/path/to/chromium python desktop/scripts/verify_native_ui.py`；它检查原生展示模式不重复绘制窗框，并能读取本机字体许可，不能代替 WKWebView 或 WebView2。
3. 在全新的 Mac 和 Windows 用户账户上分别安装并双击启动，确认没有浏览器被打开；测试导入→试听→导出；重开检查项目、草稿和语言，空闲退出后端口应释放。用两个系统分别截图；Linux/浏览器截图不能冒充这些结果。Windows 需验证 WebView2 Runtime 的缺失/已安装两种情况；默认引导安装可能联网，如需完全离线分发须单独配置 [WebView2 分发方式](https://v2.tauri.app/distribute/windows-installer/)。
4. 公开发布前分别完成[macOS 签名与公证](https://v2.tauri.app/distribute/sign/macos/)（含内嵌引擎）、[Windows 签名](https://v2.tauri.app/distribute/sign/windows/)并在干净环境测试系统警告。未签名本地构建不是已经 Gatekeeper / SmartScreen 验收的正式版。没有在脚本中写入证书、密钥或上传制品。

参考：[Tauri Sidecar 命名与打包](https://v2.tauri.app/develop/sidecar/)、[PyInstaller 用法](https://pyinstaller.org/en/stable/usage.html)、[Tauri DMG](https://v2.tauri.app/distribute/dmg/)。

**English:** The native Tauri host runs the existing editor inside the system WebView. Build each installer on a matching macOS or Windows host with the commands above. The bundled Python engine contains the app and offline UI, not FFmpeg or Qwen. Use a privately installed FFmpeg/FFprobe and optionally a trusted local Qwen runtime. A Linux engine smoke test does not certify either native installer.
