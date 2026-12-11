# 字体 / Typography

**界面**优先使用已安装的 HarmonyOS Sans SC，找不到时立即使用软件自带的 Google Noto Sans SC 界面子集。选择 **Noto Sans** 可跳过鸿蒙字体。字体与界面语言独立；改语言不会改变小说、角色名或发音语言。正文编辑器可以另外选择衬线或无衬线；时间码使用等宽字。

**Offline:** application startup, switching languages and switching fonts never contact Google or Huawei. The shipped variable font covers the app’s Chinese UI vocabulary and Latin text, with weights 100–900. It is not a full Chinese dictionary font: characters outside the subset (including those in your own manuscript) use a locally installed Noto/PingFang/YaHei or system fallback. On a minimal Linux desktop, install your distribution’s Noto CJK fonts for full manuscript coverage.

### 使用原版鸿蒙字体 / Optional original HarmonyOS Sans

1. Open [Huawei’s design resources](https://developer.huawei.com/consumer/en/design/resource/) and obtain [the official HarmonyOS Sans package](https://developer.huawei.com/images/download/general/HarmonyOS-Sans.zip). Review the license included with the download. This app does not mirror, subset or convert Huawei fonts.
2. Install the original **HarmonyOS Sans SC** faces from the package on the computer **where the interface is displayed**. On macOS use Font Book; on Windows select the font files and choose **Install**; on Linux place them in the per-user font directory (normally `~/.local/share/fonts`) and refresh the font cache.
3. Restart or reload the browser/app and select **HarmonyOS Sans** in Settings. A computer without those faces uses the bundled Noto-based font instead. Selecting the font in the app does not install it.

**授权:** Huawei permits royalty-free commercial use under the [HarmonyOS Sans Fonts License Agreement](https://github.com/openharmony/global_system_resources/blob/c97a915509a875bd29b820e6edcc8a67f9556ddb/LICENSE_Fonts); this is not the SIL OFL. Bundling unmodified fonts with qualifying software requires a prominent notice and retention of the copyright and agreement. Modifications and standalone redistribution/sale of the fonts are not permitted. See the [accompanying notice](../studio/static/LICENSE-HarmonyOS.txt).

### Google Noto Sans SC: bundled offline asset

- Upstream: [Noto Sans SC, Google Fonts](https://github.com/google/fonts/tree/2894aab31764f10f29c421bdfd2340d3b382d384/ofl/notosanssc). Copyright 2014–2021 Adobe; Reserved Font Name: **Source**.
- Distributed under the [SIL Open Font License 1.1](../studio/static/OFL-NotoSansSC.txt), not the application’s code license. The renamed **Studio UI Sans** is a subset of that font. Commercial use, bundling and subsetting are permitted subject to the OFL. The user’s manuscript and audio output are not licensed under the OFL.
- Build source: [NotoSansSC variable TTF](https://raw.githubusercontent.com/google/fonts/2894aab31764f10f29c421bdfd2340d3b382d384/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf), SHA-256 `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`.
- Optional maintainer rebuild: use Python with fontTools and Brotli, run `python scripts/build_ui_font.py /path/to/NotoSansSC.ttf` from this checkout. This checks the source digest, preserves the upstream license metadata, renames the family and builds `studio/static/studio-ui-sans.woff2` from the current UI’s characters. The runtime has no Python font dependencies.
