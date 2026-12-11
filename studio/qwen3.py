"""Optional Qwen3-TTS CustomVoice backend. Inference reads local weights only."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import threading
import wave
from pathlib import Path

MODEL_NAME = "Qwen3-TTS-12Hz-0.6B-CustomVoice"
MODEL_REV = "85e237c12c027371202489a0ec509ded67b5e4b5"
VOICES = {"serena": "Serena", "vivian": "Vivian", "dylan": "Dylan"}
_ENV = "AUDIOBOOK_QWEN3_MODEL_DIR"
_FILES = ("config.json", "model.safetensors", "tokenizer_config.json", "vocab.json", "merges.txt",
          "speech_tokenizer/config.json", "speech_tokenizer/model.safetensors")
_LOCK = threading.Lock()  # Preview and render share one engine without concurrent access.
_ENGINE = None
_ENGINE_KEY = None
_RATE = 24000
_MAX_CHARS = 115
_MAX_FRAMES = 300 * _RATE
_ALGO = "qwen3-local-v1"


class QwenError(ValueError):
    pass


def configured() -> bool:
    return bool(os.getenv(_ENV, "").strip())


def _assets():
    location = os.getenv(_ENV, "").strip()
    if not location:
        raise QwenError(f"请设置 {_ENV}，指向已下载的 Qwen3-TTS 0.6B 模型。")
    try:
        directory = Path(location).expanduser().resolve()
        items = []
        for name in _FILES:
            item = directory / name
            st = item.stat()
            if not item.is_file() or st.st_size <= 0:
                raise OSError(name)
            items.append((name, st.st_size, st.st_mtime_ns, st.st_ino))
    except (OSError, ValueError, RuntimeError) as exc:
        raise QwenError("Qwen3-TTS 模型文件不完整，请检查本机模型目录。") from exc
    return str(directory), tuple(items)


def ready() -> bool:
    try:
        _assets()
        return all(importlib.util.find_spec(lib) is not None for lib in ("qwen_tts", "torch", "numpy"))
    except (QwenError, ValueError):
        return False


def fingerprint():
    """Use installed asset identity to invalidate only this engine's cache."""
    return _ALGO, MODEL_NAME, *_assets()


def chunks(text: str) -> list[str]:
    # In particular, split at full Chinese sentence marks rather than cutting
    # mid-sentence in the model. Avoid splitting a decimal on the dot.
    sentences = re.findall(r'[^\n。！？!?]+[。！？!?]*[”」』]?|[。！？!?]+', text)
    result = []
    for sentence in sentences:
        part = sentence.strip()
        while len(part) > _MAX_CHARS:
            i = max((part.rfind(ch, _MAX_CHARS // 2, _MAX_CHARS) for ch in "，、；,; \t：:"), default=-1)
            i = i + 1 if i >= 0 else _MAX_CHARS
            result.append(part[:i].strip())
            part = part[i:].strip()
        if part:
            result.append(part)
    return result


def _load(directory: str):
    # The optional runtime imports ONNX Runtime even for CustomVoice.
    # Switch telemetry off before that dependency initializes.
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    try:
        import numpy as np
        import torch
        from qwen_tts import Qwen3TTSModel
    except (ImportError, OSError) as exc:
        raise QwenError("没有安装 Qwen3-TTS 运行库，请按 README 安装 qwen3 可选组件。") from exc

    # BF16 is faster on supported Linux hosts; float32 is the safer CPU default
    # on other platforms. No GPU or remote fallback is attempted.
    try:
        flags = Path("/proc/cpuinfo").read_text().lower()
    except OSError:
        flags = ""
    dtype = torch.bfloat16 if "avx512_bf16" in flags or "amx_bf16" in flags else torch.float32
    torch.set_num_threads(min(5, os.cpu_count() or 1))
    try:
        model = Qwen3TTSModel.from_pretrained(directory, device_map="cpu", dtype=dtype,
                                                attn_implementation="sdpa", local_files_only=True)
        if not set(VOICES).issubset({name.lower() for name in model.get_supported_speakers()}):
            raise QwenError("请选择 Qwen3-TTS 0.6B CustomVoice 权重，不是 Base 或 VoiceDesign。")
    except QwenError:
        raise
    except (ValueError, RuntimeError, OSError, TypeError) as exc:
        raise QwenError("无法加载 Qwen3-TTS；请确认权重完整且本机内存充足。") from exc
    return np, torch, model


def synthesize(text: str, voice: str, output: Path, asset_key: tuple) -> None:
    global _ENGINE, _ENGINE_KEY
    if voice not in VOICES:
        raise QwenError("请从 Qwen3-TTS 声线库选择一个声音。")
    pieces = chunks(text)
    if not pieces or not any(c.isalnum() for c in text):
        raise QwenError("这段没有可朗读的文字。")
    language = "Chinese" if re.search(r"[\u3400-\u9fff]", text) else "English"
    with _LOCK:
        if _ENGINE_KEY != asset_key or _ENGINE is None:
            _ENGINE = None
            _ENGINE_KEY = None
            _ENGINE = _load(asset_key[2])
            _ENGINE_KEY = asset_key
        np, torch, model = _ENGINE
        length = 0
        try:
            with torch.inference_mode(), torch.random.fork_rng(devices=[]), wave.open(str(output), "wb") as w:
                w.setparams((1, 2, _RATE, 0, "NONE", "not compressed"))
                for i, part in enumerate(pieces):
                    seed = int.from_bytes(hashlib.sha256((voice + "\0" + part).encode()).digest()[:4], "big")
                    torch.manual_seed(seed)
                    token_limit = max(208, min(1024, len(part) * 14))
                    audio, rate = model.generate_custom_voice(text=part, language=language,
                                                              speaker=VOICES[voice], non_streaming_mode=True,
                                                              do_sample=True, temperature=0.8,
                                                              max_new_tokens=token_limit)
                    if rate != _RATE or len(audio) != 1:
                        raise QwenError("Qwen3-TTS 返回的音频格式不符。")
                    clip = np.asarray(audio[0], dtype=np.float32).reshape(-1)
                    if clip.size > (token_limit - 2) * (_RATE / 12.5):
                        raise QwenError("朗读达到长度上限，请拆成更短的句子后重试，避免导出截断音频。")
                    if clip.size < _RATE // 7 or not np.isfinite(clip).all() or np.max(np.abs(clip)) < .002:
                        raise QwenError("Qwen3-TTS 返回了无声片段，请重试或检查文字。")
                    if i:
                        pause = round(_RATE * .16)
                        w.writeframesraw(bytes(pause * 2))
                        length += pause
                    length += clip.size
                    if length > _MAX_FRAMES:
                        raise QwenError("单段音频过长，请拆为多个配音片段。")
                    w.writeframesraw((np.clip(clip, -1., 1.) * 32767).astype("<i2").tobytes())
        except QwenError:
            raise
        except (RuntimeError, OSError, TypeError, ValueError) as exc:
            raise QwenError("Qwen3-TTS 未能完成这段朗读，请缩短段落后再试。") from exc
