"""Localize server-owned HTTP diagnostics, never project or provider content."""
from __future__ import annotations

import re


def language(header):
    """Negotiate supported languages; an absent or unsupported header defaults to zh."""
    best = (-1.0, "zh")
    for entry in (header or "").lower().split(","):
        tag, *params = entry.strip().split(";")
        tag = tag.strip().split("-")[0]
        if tag not in ("en", "zh"):
            continue
        weight = 1.0
        for param in params:
            key, sep, val = param.strip().partition("=")
            if key.strip() == "q" and sep:
                try:
                    weight = float(val)
                except ValueError:
                    weight = 0
                break
        if 0 < weight <= 1 and weight > best[0]:
            best = (weight, tag)
    return best[1]


# Entries are actual application-owned messages. Do not use substring replacement in
# arbitrary backend responses: a writer could use any of these words as a title.
_PAIRS = """无效的项目、任务或音频编号。|Invalid project, job or audio ID.
无效的任务编号。|Invalid job ID.
文件编码无效。|Invalid file encoding.
项目格式无效。|Invalid project format.
角色表或章节列表格式无效。|Invalid cast or chapter list.
章节格式无效。|Invalid chapter format.
章节编号不能重复。|Chapter IDs must be unique.
文本片段格式无效。|Invalid text segment.
片段编号不能重复。|Segment IDs must be unique.
文本超过单个项目上限。|The text exceeds the per-project limit.
创作进度格式无效。|Invalid writing progress data.
协作记录不是有效 JSON。|The collaboration record is not valid JSON.
协作记录必须是对象。|The collaboration record must be an object.
项目档案格式无效。|Invalid project library data.
版本与项目不匹配。|This revision belongs to a different project.
请选择常用音频格式，例如 WAV、MP3、M4A 或 FLAC。|Choose a supported audio format such as WAV, MP3, M4A or FLAC.
没有收到音频数据。|No audio data received.
找不到该音频，请重新上传。|Audio not found. Upload it again.
任务记录与编号不匹配。|The job record does not match its ID.
请先取消或完成任务。|Cancel the job or wait for it to finish first.
请选择 M4B、WAV 或 MP3。|Choose M4B, WAV or MP3.
没有可导出的音频或文本。|No audio or text to export.
任务队列已满，请等当前任务结束。|The queue is full. Wait for a job to finish.
当前项目中没有这个章节。|This chapter is not in the current project.
单章片段过多。|Too many segments in one chapter.
音频列表格式无效。|Invalid audio clip list.
仅可从本机访问。|Only local access is allowed.
禁止跨站请求。|Cross-site requests are not allowed.
页面不存在。|Page not found.
没有找到该文件或项目。|File or project not found.
只接受 JSON 请求。|Only JSON requests are accepted.
请求过大或为空。单文件上传上限约 26 MiB。|The request is empty or too large. The upload limit is about 26 MiB per file.
请求格式无效。|Invalid request format.
请从本机工作台的模型设置操作。|Use Model Settings in the local studio.
连接测试不接受自定义文字。|Connection tests do not accept custom text.
拆章结果超过单项目容量（1,000 章或 20,000 段），请先把原文分卷。|The result exceeds 1,000 chapters or 20,000 segments. Split the manuscript into volumes.
接口不存在。|Endpoint not found.
操作失败，请检查安装和本地权限。|Operation failed. Check your installation and local permissions.
任务已取消。再次运行会复用已完成的配音。|Job canceled. Completed clips will be reused when you run it again.
音频生成失败。|Audio generation failed.
上次运行已中断，任务不会自动继续。重新生成会复用已完成的配音。|The previous job was interrupted and will not resume automatically. Run it again to reuse completed clips.
导出文件不存在或为空，请重新生成。|The exported file is missing or empty. Export again.
设置字段无效。|Invalid settings fields.
重置参数无效。|Invalid reset parameter.
密钥含有无效字符。|The API key contains invalid characters.
片段设置格式无效。|Invalid segment settings.
声轨设置格式无效。|Invalid track settings.
声轨开关格式无效。|Invalid track switch value.
声轨文件编号无效。|Invalid track file ID.
声轨文件名无效。|Invalid track filename.
无法读取文本编码，请另存为 UTF-8 文本。|Cannot read this encoding. Save the text as UTF-8.
EPUB 文件数量或解压大小超过限制。|The EPUB has too many files or is too large when unpacked.
EPUB 有重复的文件路径。|The EPUB contains duplicate file paths.
EPUB 文件路径无效或缺少所需文件。|The EPUB contains invalid paths or is missing a required file.
不支持加密或超大 EPUB 文档。|Encrypted or oversized EPUB documents are not supported.
不支持此 EPUB 压缩方式。|This EPUB compression method is not supported.
EPUB 文档过大。|The EPUB document is too large.
EPUB 元数据包含不支持的 DTD。|The EPUB metadata contains an unsupported DTD.
EPUB 没有内容清单。|The EPUB has no manifest.
EPUB 阅读顺序引用了不存在的文档。|The EPUB reading order refers to a missing document.
不支持 EPUB 外链文档。|Externally linked EPUB documents are not supported.
EPUB 文本过大。|The EPUB text is too large.
EPUB 文本过大，请分卷导入。|The EPUB text is too large. Import one volume at a time.
需要文件名与文件数据。|A filename and file data are required.
文件过大，请分卷导入。|The file is too large. Import one volume at a time.
无效或不受支持的 EPUB 文件。|Invalid or unsupported EPUB file.
支持 TXT、Markdown 和无 DRM 的 EPUB。|Choose a TXT, Markdown or DRM-free EPUB file.
没有可导入的文字，或文本超出长度限制。|The file contains no importable text or exceeds the text limit.
需要非空文本，且不能超出长度限制。|Enter text within the length limit.
章节过多，请分卷导入。|Too many chapters. Import one volume at a time.
段落过多，请分卷导入。|Too many paragraphs. Import one volume at a time.
写作服务地址无效。|Invalid writing service URL.
STORY_BASE_URL 应为无凭据或查询参数的服务地址。|STORY_BASE_URL must not contain credentials or a query string.
写作服务需使用 HTTPS；本机服务可使用 HTTP。|The writing service requires HTTPS. HTTP is allowed on localhost.
连接写作服务失败或超时。未自动重试。|The writing service was unreachable or timed out. No automatic retry was made.
写作服务的返回过大，请减少单次生成的篇幅。|The writing service response was too large. Request a shorter passage.
服务端长度上限截断了输出，请缩短任务或提高模型输出限额。|The server truncated the output. Shorten the task or increase the model output limit.
写作服务未返回有效文本。|The writing service did not return valid text.
写作服务未返回兼容 Chat Completions 的文本响应。|The writing service did not return a Chat Completions-compatible text response.
单次生成内容超过限制。|The generated content exceeds the limit for a single request.
尚未配置写作服务：请设置 STORY_BASE_URL 和 STORY_MODEL，或使用本地兼容服务。|No writing service is configured. Set STORY_BASE_URL and STORY_MODEL, or use a compatible local service.
远程写作服务必须配置 STORY_API_KEY。|Set STORY_API_KEY to use a remote writing service.
未知的协作智能体。|Unknown collaboration agent.
智能体输入超过限制，请分章处理。|The agent input is too large. Process one chapter at a time.
请先填写创作目标、导入章节或提供草稿。|Enter a writing goal, import a chapter or provide a draft first.
请指定有效模型或配置 STORY_MODEL。|Specify a valid model or configure STORY_MODEL.
写作请求必须是一个对象。|The writing request must be an object.
不支持此写作环节。|Unsupported writing stage.
length 需为 short、medium 或 long。|Set length to short, medium or long.
单次写作的章数须为 1 到 24。|Choose between 1 and 24 chapters per request.
请先提供故事构想。|Enter a story premise first.
生成正文需要大纲或故事构想。|Provide an outline or a premise to generate a draft.
此步骤需要大纲。|This step requires an outline.
修订大纲需要大纲审稿意见。|Review the outline before revising it.
请提供要审阅或修订的正文。|Provide a draft to review or revise.
修订需要提供审稿意见。|Review notes are required for revision.
models 必须是环节名到模型名的映射。|Map each writing stage to a model name in models.
按环节指定的模型无效。|Invalid model for this stage.
当前章节序号不在计划范围内。|The chapter number is outside the planned range.
本次写作中断，未自动重试。已返回此前完成的内容。|Writing was interrupted. Completed work was returned without an automatic retry.
请选择需要标注的章节。|Select chapters to annotate.
章节缺少段落数组。|A chapter is missing its paragraph list.
请选择较小的章节范围。|Select fewer chapters.
段落格式错误。|Invalid paragraph format.
段落 ID、角色或正文无效。|Invalid paragraph ID, speaker or text.
每次最多建议 80 个待定台词；请分章或选取较小段落范围。|Select at most 80 unassigned lines per request. Try one chapter or fewer paragraphs.
标注上下文超过限制，请分章或选取较小段落范围。|The annotation context is too large. Select one chapter or fewer paragraphs.
请先配置 STORY_MODEL 或 STORY_CAST_MODEL。|Configure STORY_MODEL or STORY_CAST_MODEL first.
模型未返回有效的角色建议 JSON；原文未改动。|The model did not return valid JSON for casting suggestions. The original text is unchanged.
模型返回的角色建议格式不正确；原文未改动。|The casting suggestions have an invalid format. The original text is unchanged.
模型返回了超出目标范围的角色建议；原文未改动。|The casting suggestions exceed the selected range. The original text is unchanged.
模型返回了意外字段；原文未改动。|The model returned unexpected fields. The original text is unchanged.
模型返回未知、重复或已标注的段落 ID；原文未改动。|The model returned unknown, duplicate or already assigned paragraph IDs. The original text is unchanged.
模型返回无效角色名；原文未改动。|The model returned an invalid speaker name. The original text is unchanged.
请设置 AUDIOBOOK_QWEN3_MODEL_DIR，指向已下载的 Qwen3-TTS 0.6B 模型。|Set AUDIOBOOK_QWEN3_MODEL_DIR to the downloaded Qwen3-TTS 0.6B model directory.
Qwen3-TTS 模型文件不完整，请检查本机模型目录。|The Qwen3-TTS model files are incomplete. Check the local model directory.
没有安装 Qwen3-TTS 运行库，请按 README 安装 qwen3 可选组件。|The Qwen3-TTS runtime is missing. Install the qwen3 optional dependencies as described in the README.
请选择 Qwen3-TTS 声线：Serena、Vivian 或 Dylan。|Choose a Qwen3-TTS voice: Serena, Vivian or Dylan.
请选择 Qwen3-TTS 0.6B CustomVoice 权重，不是 Base 或 VoiceDesign。|Choose Qwen3-TTS 0.6B CustomVoice weights, not Base or VoiceDesign.
无法加载 Qwen3-TTS；请确认权重完整且本机内存充足。|Could not load Qwen3-TTS. Check the model files and available memory.
请从 Qwen3-TTS 声线库选择一个声音。|Choose a voice from the Qwen3-TTS voice library.
这段没有可朗读的文字。|This segment contains no readable text.
Qwen3-TTS 返回的音频格式不符。|Qwen3-TTS returned an unexpected audio format.
朗读达到长度上限，请拆成更短的句子后重试，避免导出截断音频。|Speech reached the length limit. Split the passage into shorter sentences to avoid truncated audio.
Qwen3-TTS 返回了无声片段，请重试或检查文字。|Qwen3-TTS returned a silent clip. Check the text and try again.
单段音频过长，请拆为多个配音片段。|This clip is too long. Split it into shorter segments.
Qwen3-TTS 未能完成这段朗读，请缩短段落后再试。|Qwen3-TTS could not finish this passage. Shorten the text and try again.
当前 Flite 声线只支持英文。朗读中文，请切换到支持普通话的声线（例如本机 eSpeak NG 的 Mandarin，或 macOS 已安装的普通话语音）。|This Flite voice supports English only. To read Chinese, choose a Mandarin voice in eSpeak NG or macOS.
无效 PCM 格式|Invalid PCM format
素材超出时长限制|The audio asset exceeds the duration limit.
混音样本数量与章节长度不符|The mix sample count does not match the chapter length.
不支持该语音服务。|Unsupported TTS provider
无效的声线编号。|Invalid voice ID
未知的语音引擎。|Unknown voice engine
声线与所选服务不匹配。|Voice does not match the selected provider
若要使用在线声线，请明确选择兼容的语音服务。|Select the compatible TTS provider explicitly to use an online voice
没有可用的离线语音引擎。请安装 eSpeak NG 或带 Flite 的 FFmpeg，或配置兼容的语音服务。|No offline speech engine available. Install eSpeak NG or FFmpeg with Flite, or configure a compatible speech API.
没有可用的普通话声线。请安装 eSpeak NG 或 macOS 普通话声线，或选择兼容的语音服务。|No Mandarin voice installed. Install an eSpeak NG Mandarin voice or a macOS Chinese voice, or choose a compatible TTS service.
请在服务器环境中设置 AUDIOBOOK_TTS_BASE_URL；项目不能覆盖此地址。|Set AUDIOBOOK_TTS_BASE_URL in the server environment; a project cannot override the destination.
语音服务地址必须使用 HTTPS；本机回环地址可以使用 HTTP。|TTS base URL must be HTTPS, or HTTP on loopback.
无效的语音模型。|Invalid speech model
语音服务返回的数据超出大小或时间限制。|Speech response exceeded size or time limit
无法连接到已配置的语音服务。|Could not reach the configured TTS endpoint.
语速须在 0.5 到 2.0 之间。|Speech speed must be between 0.5 and 2.0
语音引擎未返回声音，或片段超出长度限制。|Speech engine returned no sound, or the segment exceeded its limit
语音引擎返回了无效的 PCM 音频。|Invalid PCM returned from speech engine
无效的标题。|Invalid title
有声书超过了输出时长上限。|Book exceeds the maximum output duration
音频合成超时。|Audio assembly timed out
音频时长超过限制。|Audio duration exceeds the limit
读取时音频文件已截断。|Audio file was truncated while reading
解码的音频片段无效或时长过长。|Invalid or overlong decoded audio segment
请选择 .m4b、.mp3 或 .wav 格式输出。|Choose .m4b, .mp3 or .wav for the output
每本书需要 1 到 2000 个非空章节。|A book must have 1–2000 nonempty chapters
每章至少需要一个音频片段。|Each chapter needs at least one audio clip
每本书不能超过 100000 个音频片段。|A book cannot exceed 100000 audio clips
导出目标不能覆盖输入文件。|Export destination cannot replace an input file
WAV 导出后的采样数不符。|WAV export did not preserve the sample count
M4B 导出文件为空。|M4B export is empty"""
EN = dict(line.split("|", 1) for line in _PAIRS.splitlines())
ZH = {v: k for k, v in EN.items()}
_FIELDS = {
    "标题": "Title", "原文": "Source text", "角色": "Speaker", "声线": "Voice",
    "章节编号": "Chapter ID", "片段编号": "Segment ID", "朗读文本": "Narration text",
    "章节名": "Chapter title", "创作内容": "Writing", "协作记录": "Collaboration record",
    "阶段模型": "Stage model", "项目档案": "Project library", "文件名": "Filename",
    "试听文本": "Preview text", "模型名称": "Model name", "服务地址": "Service URL",
    "密钥": "API key", "声轨增益": "Track gain",
}


def diagnostic(value, locale):
    if not isinstance(value, str):
        return value
    if locale == "en":
        if value in EN:
            return EN[value]
        for field, label in _FIELDS.items():
            if value == f"{field}格式无效。":
                return f"Invalid {label.lower()}."
            if value.startswith(field):
                rest = value[len(field):]
                m = re.fullmatch(r"不能为空且长度不能超过 (\d+) 个字符。", rest)
                if m:
                    return f"{label} is required and must not exceed {m[1]} characters."
                m = re.fullmatch(r"格式无效或超过 (\d+) 个字符。", rest)
                if m:
                    return f"{label} is invalid or exceeds {m[1]} characters."
        m = re.fullmatch(r"(声轨增益|speed|pitch|lead|tail|denoise)超出有效范围 \(([-\d.]+)–([-\d.]+)\)。", value)
        if m:
            return f"{_FIELDS.get(m[1], m[1].capitalize())} must be between {m[2]} and {m[3]}."
        specs = (
            (r"写作服务返回 HTTP (\d+)；请检查配置。未自动重试。", "The writing service returned HTTP {}. Check its configuration. No automatic retry was made."),
            (r"写作字段 (\w+) 不是文本或超过长度限制。", "Writing field {} is not text or exceeds the length limit."),
            (r"未配置 (\w+) 模型；请设置 STORY_MODEL 或对应环节的模型。", "No model configured for {}. Set STORY_MODEL or choose a model for the stage."),
        )
    else:
        if value in ZH:
            return ZH[value]
        specs = (
            (r"Required program not installed: (.+)", "未安装所需程序：{}。"),
            (r"Offline voice is not installed: (.+)", "未安装离线声线：{}。"),
            (r"TTS endpoint returned HTTP (\d+); check its model, voice and environment settings\.", "语音服务返回 HTTP {}；请检查模型、声线和环境设置。"),
            (r"Speech text must be nonempty and at most (\d+) characters", "朗读文字不能为空，且不能超过 {} 个字符。"),
            (r"Missing, empty, or oversized input: (.+)", "输入文件缺失、为空或过大：{}。"),
            (r"Unsupported input audio format: (.+)", "不支持的输入音频格式：{}。"),
            (r"(.+): unable to complete within the configured limits", "{}：未能在设定限制内完成。"),
        )
    for pattern, template in specs:
        m = re.fullmatch(pattern, value)
        if m:
            return template.format(*m.groups())
    # FFmpeg, codecs and providers may supply useful, unrecognized diagnostics.
    return value


def localize_response(payload, locale):
    if not isinstance(payload, dict):
        return payload

    def errors(obj):
        return ({**obj, "error": diagnostic(obj["error"], locale)}
                if isinstance(obj, dict) and "error" in obj else obj)

    result = errors(payload)
    if "job" in result:
        result = {**result, "job": errors(result["job"])}
    if "jobs" in result and isinstance(result["jobs"], list):
        result = {**result, "jobs": [errors(job) for job in result["jobs"]]}
    if locale == "en" and isinstance(result.get("voices"), list):
        # Only these three display names are created by our eSpeak adapter.
        # Other names may be a user-entered voice, an ID, or a provider trademark.
        names = {"普通话 · 女声": "Mandarin · Female", "普通话 · 男声": "Mandarin · Male",
                 "普通话 · 耳语": "Mandarin · Whisper"}
        result = {**result, "voices": [
            {**v, "name": names[v["name"]]} if isinstance(v, dict)
            and v.get("provider") == "espeak" and v.get("name") in names else v
            for v in result["voices"]
        ]}
    return result
