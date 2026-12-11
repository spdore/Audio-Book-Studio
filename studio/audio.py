"""AudioBook Studio audio I/O. No cloud calls occur unless a cloud voice/provider is chosen.

Per-segment cache stores completed WAV files only. Provider credentials and endpoint
configuration belong to the operator's environment, never an imported book.
"""

from __future__ import annotations

import array
import sys
import hashlib
import ipaddress
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import qwen3, sound

RATE = 24000
WIDTH = 2
MAX_TEXT = 12000
MAX_SYNTH_BYTES = 96 * 1024 * 1024
MAX_IMPORT_BYTES = 2 * 1024**3
MAX_CLIP_SECONDS = 3 * 3600
MAX_BOOK_SECONDS = 48 * 3600
CACHE_VERSION = 1
_FLITE = ("slt", "awb", "rms", "kal", "kal16")
_EXT = {".wav": "wav", ".wave": "wav", ".aif": "aiff", ".aiff": "aiff",
        ".mp3": "mp3", ".m4a": "mov", ".m4b": "mov", ".mp4": "mov",
        ".flac": "flac", ".ogg": "ogg", ".opus": "ogg", ".aac": "aac",
        ".webm": "matroska", ".mka": "matroska"}
# Serialize identical in-flight clips inside one process without an ever-growing map.
_LOCKS = [threading.Lock() for _ in range(64)]


class AudioError(ValueError):
    """Actionable, user-facing audio problem."""


def _tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise AudioError(f"Required program not installed: {name}")
    return path


def _run(args: list[str], *, cwd: Path | None = None, data: bytes | None = None,
         timeout: float = 120) -> bytes:
    try:
        p = subprocess.run(args, input=data, stdin=None if data is not None else subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
                           cwd=cwd, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioError(f"{Path(args[0]).name}: unable to complete within the configured limits") from exc
    if p.returncode:
        tail = p.stderr.decode("utf-8", "replace").strip()[-600:]
        raise AudioError(f"{Path(args[0]).name}: {tail or 'audio operation failed'}")
    return p.stdout


def _provider(config: dict[str, Any]) -> str:
    value = config.get("provider") or config.get("backend") or "auto"
    if value == "local":
        value = "auto"
    if value not in ("auto", "espeak", "flite", "say", "openai", "qwen3"):
        raise AudioError("Unsupported TTS provider")
    return value


@lru_cache(maxsize=16)
def _local_voices(espeak: str | None, say: str | None, ffmpeg: str | None) -> tuple[tuple[str, str, str, str], ...]:
    result: list[tuple[str, str, str, str]] = []
    if espeak:
        try:
            lines = _run([espeak, "--voices"], timeout=10).decode("utf-8", "replace").splitlines()
            seen = set()
            for line in lines:
                cols = line.split()
                if len(cols) < 4 or not cols[0].isdigit():
                    continue
                lang = cols[1]
                if lang not in seen:
                    result.append((f"espeak:{lang}", cols[3].replace("_", " "), lang, "espeak"))
                    seen.add(lang)
            # Expose distinct timbres without changing the language of the script.
            # Some distributions omit variant data; only expose voices advertised locally.
            mandarin = next((code for code in ("cmn", "zh") if code in seen), None)
            if mandarin:
                variant_rows = _run([espeak, "--voices=variant"], timeout=10).decode("utf-8", "replace")
                variants = set(re.findall(r"!v/([^\s]+)", variant_rows))
                for code, label in (("f3", "女声"), ("m2", "男声"), ("whisper", "耳语")):
                    if code in variants:
                        result.append((f"espeak:{mandarin}+{code}", f"普通话 · {label}", mandarin, "espeak"))
        except AudioError:
            pass
    if say:
        try:
            for line in _run([say, "-v", "?"], timeout=10).decode("utf-8", "replace").splitlines():
                match = re.match(r"^(.+?)\s+([a-z]{2,3}[_-][A-Za-z_]+)\s+#", line)
                if match:
                    name, lang = match.groups()
                    result.append((f"say:{name}", name, lang, "say"))
        except AudioError:
            pass
    if ffmpeg:
        try:
            filters = _run([ffmpeg, "-hide_banner", "-filters"], timeout=10)
            if b" flite " in filters:
                result.extend((f"flite:{name}", f"{name.upper()} (Flite)", "en-US", "flite") for name in _FLITE)
        except AudioError:
            pass
    return tuple(result)


def voices(config: dict | None = None) -> list[dict[str, str]]:
    """Return installed local voices, or operator-configured compatible API voice IDs."""
    provider = _provider(config or {})
    if provider == "openai":
        names = [s.strip() for s in os.environ.get("AUDIOBOOK_TTS_VOICES", "alloy,nova,onyx").split(",")]
        rows = [(f"openai:{v}", v, "multilingual", "openai") for v in names if v]
    else:
        rows = [v for v in _local_voices(shutil.which("espeak-ng") or shutil.which("espeak"),
                                         shutil.which("say"), shutil.which("ffmpeg"))
                if provider == "auto" or v[3] == provider]
    if provider in ("auto", "qwen3") and qwen3.ready():
        rows[0:0] = [(f"qwen3:{v}", name, "zh-CN / en", "qwen3") for v, name in qwen3.VOICES.items()]
    return [dict(id=i, name=n, language=l, provider=p) for i,n,l,p in rows]


def _resolve_voice(voice: str, config: dict, text: str) -> tuple[str, str]:
    provider = _provider(config)
    if not isinstance(voice, str) or len(voice) > 200 or any(ord(c) < 32 for c in voice):
        raise AudioError("Invalid voice ID")
    if ":" in voice:
        explicit, voice = voice.split(":", 1)
        if explicit not in {"espeak", "say", "flite", "openai", "qwen3"}:
            raise AudioError("Unknown voice engine")
        if provider not in ("auto", explicit):
            raise AudioError("Voice does not match the selected provider")
        # A book's voice label alone must not silently opt in to a billable remote API.
        if explicit == "openai" and provider != "openai":
            raise AudioError("Select the compatible TTS provider explicitly to use an online voice")
        provider = explicit
    if provider == "openai":
        return provider, "alloy" if voice in ("", "default") else voice
    chinese = bool(re.search(r"[\u3400-\u9fff]", text))
    if provider == "auto" and chinese and qwen3.configured() and voice in ("", "default", "auto"):
        provider = "qwen3"
    if provider == "qwen3":
        try:
            qwen3.fingerprint()
        except qwen3.QwenError as exc:
            raise AudioError(str(exc)) from exc
        if not qwen3.ready():
            raise AudioError("没有安装 Qwen3-TTS 运行库，请按 README 安装 qwen3 可选组件。")
        chosen = "serena" if voice in ("", "default", "auto") else voice.lower()
        if chosen not in qwen3.VOICES:
            raise AudioError("请选择 Qwen3-TTS 声线：Serena、Vivian 或 Dylan。")
        return provider, chosen
    rows = voices({"provider": provider})
    if not rows:
        raise AudioError("No offline speech engine available. Install eSpeak NG or FFmpeg with Flite, or configure a compatible speech API.")
    if voice in ("", "default", "auto"):
        if chinese:
            matching = [r for r in rows if r["language"].lower().replace("_", "-").startswith(("zh", "cmn"))]
            if not matching:
                raise AudioError("No Mandarin voice installed. Install an eSpeak NG Mandarin voice or a macOS Chinese voice, or choose a compatible TTS service.")
        else:
            matching = [r for r in rows if r["language"].lower().startswith("en")] or rows
        chosen = matching[0]
    else:
        matches = [r for r in rows if r["id"].partition(":")[2] == voice]
        if not matches:
            raise AudioError(f"Offline voice is not installed: {voice}")
        chosen = matches[0]
    if chosen["provider"] == "flite" and chinese:
        raise AudioError("当前 Flite 声线只支持英文。朗读中文，请切换到支持普通话的声线（例如本机 eSpeak NG 的 Mandarin，或 macOS 已安装的普通话语音）。")
    return chosen["provider"], chosen["id"].partition(":")[2]


def _tts_endpoint(config: dict) -> tuple[str, str]:
    base = os.environ.get("AUDIOBOOK_TTS_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    requested = config.get("base_url")
    if requested and str(requested).rstrip("/") != base:
        raise AudioError("Set AUDIOBOOK_TTS_BASE_URL in the server environment; a project cannot override the destination.")
    url = urllib.parse.urlsplit(base)
    try:
        loopback = url.hostname == "localhost" or ipaddress.ip_address(url.hostname or "").is_loopback
    except ValueError:
        loopback = False
    if not url.hostname or url.username or url.password or url.query or url.fragment or not (
        url.scheme == "https" or (url.scheme == "http" and loopback)
    ):
        raise AudioError("TTS base URL must be HTTPS, or HTTP on loopback.")
    model = config.get("model") or os.environ.get("AUDIOBOOK_TTS_MODEL", "tts-1")
    if not isinstance(model, str) or not model.strip() or len(model) > 256:
        raise AudioError("Invalid speech model")
    return base + "/audio/speech", model


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _remote_wav(text: str, voice: str, config: dict, speed: float, output: Path) -> None:
    endpoint, model = _tts_endpoint(config)
    key = os.environ.get("AUDIOBOOK_TTS_API_KEY", "")
    payload = json.dumps(dict(model=model, voice=voice, input=text, speed=speed, response_format="wav")).encode()
    headers = {"Content-Type":"application/json", "Accept":"audio/wav"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirect())
    deadline = time.monotonic() + 180
    try:
        with opener.open(request, timeout=90) as reply, output.open("wb") as sink:
            size = 0
            while chunk := reply.read(65536):
                size += len(chunk)
                if size > MAX_SYNTH_BYTES or time.monotonic() > deadline:
                    raise AudioError("Speech response exceeded size or time limit")
                sink.write(chunk)
    except urllib.error.HTTPError as exc:
        raise AudioError(f"TTS endpoint returned HTTP {exc.code}; check its model, voice and environment settings.") from None
    except (OSError, urllib.error.URLError) as exc:
        raise AudioError("Could not reach the configured TTS endpoint.") from None


def _canonical_frames(path: Path) -> int:
    """Validate the standard PCM wave, including the last frame (truncated cache != hit)."""
    try:
        with wave.open(str(path), "rb") as w:
            frames = w.getnframes()
            if (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getcomptype()) != (1, 2, RATE, "NONE") or not frames:
                return 0
            if frames * WIDTH > path.stat().st_size:
                return 0
            w.setpos(frames - 1)
            return frames if len(w.readframes(1)) == WIDTH else 0
    except (OSError, ValueError, EOFError, wave.Error, OverflowError):
        return 0


def synthesize(text: str, voice: str, cache_dir: Path, config: dict | None = None) -> Path:
    """Render text as actual speech. Return path to validated mono 24 kHz 16-bit WAV."""
    config = config or {}
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT or "\x00" in text:
        raise AudioError(f"Speech text must be nonempty and at most {MAX_TEXT} characters")
    provider, chosen = _resolve_voice(voice, config, text)
    try:
        speed = float(config.get("speed", 1.0))
    except (TypeError, ValueError):
        raise AudioError("Speech speed must be between 0.5 and 2.0") from None
    if not math.isfinite(speed) or not .5 <= speed <= 2.0:
        raise AudioError("Speech speed must be between 0.5 and 2.0")
    try:
        qwen_key = qwen3.fingerprint() if provider == "qwen3" else None
    except qwen3.QwenError as exc:
        raise AudioError(str(exc)) from exc
    options = [_tts_endpoint(config) if provider == "openai" else qwen_key, config.get("voice_revision", "")]
    fx = sound.segment(config)
    gain = sound.number(config.get("gain",0),-120,6,"增益")
    filters = []
    pitch = fx.get("pitch",0)
    if pitch:
        factor = 2**(pitch/12)
        filters.extend([f"aresample={RATE}",f"asetrate={round(RATE*factor)}",f"aresample={RATE}",f"atempo={1/factor:.8f}"])
    if fx.get("denoise"): filters.append(f"afftdn=nr={2+28*fx['denoise']:.3f}")
    if gain: filters.append("volume=0" if gain<=-120 else f"volume={gain}dB")
    if fx.get("lead"): filters.append(f"adelay={round(fx['lead']*1000)}:all=1")
    if fx.get("tail"): filters.append(f"apad=pad_dur={fx['tail']}")
    if filters: options += filters
    key = hashlib.sha256(json.dumps([CACHE_VERSION, text, provider, chosen, speed, options], ensure_ascii=False).encode()).hexdigest()
    directory = Path(cache_dir).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{key}.wav"
    with _LOCKS[int(key[:2], 16) % len(_LOCKS)]:
        if target.is_file() and _canonical_frames(target):
            return target
        ff = _tool("ffmpeg")
        with tempfile.TemporaryDirectory(prefix=".render-", dir=directory) as scratch:
            tmp = Path(scratch)
            raw = tmp / "raw.wav"
            canonical = tmp / "clip.wav"
            post_filter: list[str] = []
            if provider == "espeak":
                exe = shutil.which("espeak-ng") or _tool("espeak")
                _run([exe, "-v", chosen, "-s", str(round(speed * 175)), "-w", str(raw), "--stdin"], data=text.encode("utf-8"))
            elif provider == "say":
                raw = tmp / "raw.aiff"
                (tmp / "line.txt").write_text(text, encoding="utf-8")
                _run([_tool("say"), "-v", chosen, "-r", str(round(speed * 175)), "-o", str(raw), "-f", str(tmp / "line.txt")])
            elif provider == "flite":
                (tmp / "line.txt").write_text(text, encoding="utf-8")
                _run([ff, "-v", "error", "-nostdin", "-threads", "1", "-f", "lavfi", "-i",
                      f"flite=textfile=line.txt:voice={chosen}", "-c:a", "pcm_s16le", "-fs", str(MAX_SYNTH_BYTES), str(raw)], cwd=tmp)
                if speed != 1:
                    post_filter = ["-af", f"atempo={speed}"]
            elif provider == "qwen3":
                try:
                    qwen3.synthesize(text, chosen, raw, qwen_key)
                except qwen3.QwenError as exc:
                    raise AudioError(str(exc)) from exc
                if speed != 1:
                    post_filter = ["-af", f"atempo={speed}"]
            else:
                _remote_wav(text, chosen, config, speed, raw)
            if not raw.is_file() or not 0 < raw.stat().st_size < MAX_SYNTH_BYTES:
                raise AudioError("Speech engine returned no sound, or the segment exceeded its limit")
            if filters:
                post_filter = ["-af", ",".join(([post_filter[1]] if post_filter else []) + filters)]
            _run([ff, "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file,pipe", "-f", _EXT[raw.suffix],
                  "-i", str(raw), "-map", "0:a:0", *post_filter, "-ar", str(RATE), "-ac", "1",
                  "-c:a", "pcm_s16le", "-fs", str(MAX_SYNTH_BYTES), str(canonical)])
            if not _canonical_frames(canonical) or canonical.stat().st_size >= MAX_SYNTH_BYTES:
                raise AudioError("Invalid PCM returned from speech engine")
            os.replace(canonical, target)
        return target


def _metadata(value: str) -> str:
    if not isinstance(value, str) or len(value) > 2048 or "\x00" in value:
        raise AudioError("Invalid title")
    line = " ".join(value.splitlines())
    return "".join("\\" + ch if ch in "\\=;#" else ch for ch in line)


def _copy_audio(source: Path, sink, scratch: Path, remaining: int, deadline: float) -> int:
    """Append decoded PCM and return the number of sample frames (not estimated seconds)."""
    allowance = min(remaining, MAX_CLIP_SECONDS * RATE)
    if allowance <= 0:
        raise AudioError("Book exceeds the maximum output duration")
    if time.monotonic() >= deadline:
        raise AudioError("Audio assembly timed out")
    if not source.is_file() or not 0 < source.stat().st_size <= MAX_IMPORT_BYTES:
        raise AudioError(f"Missing, empty, or oversized input: {source.name}")
    if source.suffix.lower() not in _EXT:
        raise AudioError(f"Unsupported input audio format: {source.suffix or '(no extension)'}")
    frames = _canonical_frames(source) if source.suffix.lower() in (".wav", ".wave") else 0
    if frames:
        if frames > allowance:
            raise AudioError("Audio duration exceeds the limit")
        copied = 0
        with wave.open(str(source), "rb") as w:
            while chunk := w.readframes(65536):
                sink.write(chunk)
                copied += len(chunk)
        if copied != frames * WIDTH:
            raise AudioError("Audio file was truncated while reading")
        return frames
    canonical = scratch / "decoded.raw"
    # Explicit demuxer + protocol allowlist: a file disguised as audio cannot load remote playlists.
    # A size cap plus one extra frame lets us reject, not silently truncate, an overlong source.
    _run([_tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-xerror", "-protocol_whitelist", "file,pipe",
          "-f", _EXT[source.suffix.lower()], "-i", str(source), "-map", "0:a:0",
          "-ar", str(RATE), "-ac", "1", "-c:a", "pcm_s16le", "-f", "s16le",
          "-fs", str((allowance + 1) * WIDTH), str(canonical)],
         timeout=max(.1, min(300, deadline-time.monotonic())))
    size = canonical.stat().st_size
    if not size or size % WIDTH or size > allowance * WIDTH:
        raise AudioError("Invalid or overlong decoded audio segment")
    with canonical.open("rb") as f:
        shutil.copyfileobj(f, sink, 1024 * 1024)
    canonical.unlink()
    return size // WIDTH


def peaks(path):
    with wave.open(str(path),"rb") as w:
        count=w.getnframes(); rate=w.getframerate()
        if not count or w.getsampwidth()!=2 or w.getnchannels()!=1: raise AudioError("无效 PCM 格式")
        out=[]; buckets=min(120,count)
        for i in range(buckets):
            size=(i+1)*count//buckets-i*count//buckets
            # Bound per-bin reads: long imported clips sample a short window per bin.
            w.setpos(i*count//buckets)
            samples=array.array("h"); samples.frombytes(w.readframes(min(size,4096)))
            if sys.byteorder!="little": samples.byteswap()
            out.append(round(max(map(abs,samples),default=0)/32768,3))
        return {"duration":count/rate,"peaks":out}

def asset_peaks(path):
    if _canonical_frames(path): return peaks(path)
    # Decode a low-rate mono proxy with explicit demuxer and bounded decoded duration.
    with tempfile.TemporaryDirectory() as temp:
        proxy=Path(temp)/"proxy.wav"
        _run([_tool("ffmpeg"),"-nostdin","-v","error","-protocol_whitelist","file,pipe","-f",_EXT[path.suffix.lower()],"-i",str(path),"-map","0:a:0","-c:a","pcm_s16le","-ar","1000","-ac","1","-t",str(MAX_CLIP_SECONDS+1),str(proxy)])
        info=peaks(proxy)
        if info["duration"]>MAX_CLIP_SECONDS: raise AudioError("素材超出时长限制")
        return info

def export_book(chapters: list[tuple[str, list[Path]]], target: Path, title: str, *, beds=()) -> Path:
    """Assemble ordered clips into M4B/AAC with chapter markers, or unchaptered PCM WAV.

    Imported WAV, MP3, FLAC, AAC, M4A/B, Ogg/Opus, AIFF and WebM audio can be mixed.
    Never touch an existing output until the new complete file is ready.
    """
    target = Path(target).resolve()
    extension = target.suffix.lower()
    if extension not in (".wav", ".m4b", ".mp3"):
        raise AudioError("Choose .m4b, .mp3 or .wav for the output")
    if not chapters or len(chapters) > 2000:
        raise AudioError("A book must have 1–2000 nonempty chapters")
    count = 0
    for name, paths in chapters:
        _metadata(name)
        if not paths:
            raise AudioError("Each chapter needs at least one audio clip")
        count += len(paths)
        if count > 100000:
            raise AudioError("A book cannot exceed 100000 audio clips")
        if any(Path(p).resolve() == target for p in paths):
            raise AudioError("Export destination cannot replace an input file")
    # Trailing backslashes trigger a continuation quirk in FFmpeg's ffmetadata reader.
    # Pass those exceptional tag values as literal argv entries instead.
    overrides: list[str] = []
    def tag_for(value, scope):
        escaped = _metadata(value)
        if escaped.endswith(chr(92)):
            overrides.extend([scope, "title=" + " ".join(value.splitlines())])
            return "title=Untitled"
        return "title=" + escaped
    meta = [";FFMETADATA1", tag_for(title, "-metadata")]
    target.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 7200
    # WAV has a 32-bit RIFF size field; M4B can cover a longer book.
    max_frames = min(MAX_BOOK_SECONDS * RATE, (2**32 - 128) // WIDTH) if extension == ".wav" else MAX_BOOK_SECONDS * RATE
    with tempfile.TemporaryDirectory(prefix=".assemble-", dir=target.parent) as scratch:
        tmp = Path(scratch)
        raw, output = tmp / "book.raw", tmp / ("book" + extension)
        frames = 0
        with raw.open("wb") as sink:
            for index, (name, paths) in enumerate(chapters):
                start = frames
                for p in paths:
                    frames += _copy_audio(Path(p).resolve(), sink, tmp, max_frames - frames, deadline)
                meta.extend(["[CHAPTER]", f"TIMEBASE=1/{RATE}", f"START={start}", f"END={frames}", tag_for(name, f"-metadata:c:{index}")])
        if beds:
            args=[_tool("ffmpeg"),"-nostdin","-v","error","-f","s16le","-ar",str(RATE),"-ac","1","-i",str(raw)]
            filters=[]
            for i,(bed,level) in enumerate(beds,1):
                level=sound.number(level,-120,6,"音轨增益")
                args += ["-stream_loop","-1","-protocol_whitelist","file,pipe","-f",_EXT[bed.suffix.lower()],"-i",str(bed)]
                filters.append(f"[{i}:a:0]volume={level}dB[b{i}]")
            names="".join(f"[b{i}]" for i in range(1,len(beds)+1))
            filters.append(f"[0:a]{names}amix=inputs={len(beds)+1}:duration=first:normalize=0,alimiter=limit=0.98:level=false:latency=true[m]")
            mixed=tmp/"mixed.raw"
            _run(args+["-filter_complex",";".join(filters),"-map","[m]","-ar",str(RATE),"-ac","1","-c:a","pcm_s16le","-f","s16le","-t",str(frames/RATE),str(mixed)],timeout=max(.1,deadline-time.monotonic()))
            if mixed.stat().st_size!=frames*WIDTH: raise AudioError("混音样本数量与章节长度不符")
            raw=mixed
        if extension == ".wav":
            with wave.open(str(output), "wb") as w, raw.open("rb") as samples:
                w.setparams((1, WIDTH, RATE, frames, "NONE", "not compressed"))
                while chunk := samples.read(1024 * 1024):
                    w.writeframesraw(chunk)
            if _canonical_frames(output) != frames:
                raise AudioError("WAV export did not preserve the sample count")
        elif extension == ".mp3":
            _run([_tool("ffmpeg"),"-nostdin","-v","error","-f","s16le","-ar",str(RATE),"-ac","1","-i",str(raw),"-metadata","title="+title,"-c:a","libmp3lame","-b:a","320k","-ar","44100",str(output)],timeout=max(.1,deadline-time.monotonic()))
        else:
            metadata = tmp / "chapters.ffmeta"
            metadata.write_text("\n".join(meta)+"\n", encoding="utf-8")
            _run([_tool("ffmpeg"), "-v", "error", "-nostdin", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                  "-i", str(raw), "-f", "ffmetadata", "-i", str(metadata), "-map", "0:a:0", "-map_metadata", "1",
                  "-map_chapters", "1", *overrides, "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart",
                  "-f", "ipod", str(output)], timeout=max(.1, deadline-time.monotonic()))
            if output.stat().st_size < 32:
                raise AudioError("M4B export is empty")
        os.replace(output, target)
    return target
