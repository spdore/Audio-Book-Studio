"""Local-only HTTP front door for the writing, casting and export tools."""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import os
import re
import shutil
import tempfile
import threading
import uuid
from datetime import datetime, timezone
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from . import job_history, ui_locale
from . import audio, story, sound
from .settings import WritingSettings

MAX_BODY = 36 * 1024 * 1024
STATIC = Path(__file__).with_name("static")
ID = re.compile(r"[0-9a-f]{32}")
AUDIO_SUFFIXES = {".aac", ".aif", ".aiff", ".flac", ".m4a", ".m4b", ".mp3", ".ogg", ".opus", ".wav", ".webm"}


def ident(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("无效的项目、任务或音频编号。")
    return value


def string(value, limit, field, *, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"{field}不能为空且长度不能超过 {limit} 个字符。" if required else f"{field}格式无效或超过 {limit} 个字符。")
    return value


def atomic_json(path: Path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def decoded(obj):
    try:
        return base64.b64decode(obj.get("data", ""), validate=True)
    except (binascii.Error, TypeError) as e:
        raise ValueError("文件编码无效。") from e


def text_chunks(text, limit=800):
    """Keep long narration useful for backends with per-request text limits."""
    remaining = text.strip()
    while len(remaining) > limit:
        cut = max(remaining.rfind(p, limit // 3, limit) for p in "。！？；.!?;\n ")
        cut = cut + 1 if cut >= 0 else limit
        if remaining[:cut].strip():
            yield remaining[:cut].strip()
        remaining = remaining[cut:].strip()
    if remaining:
        yield remaining


class Studio:
    def __init__(self, data: Path):
        self.data = data.expanduser().resolve()
        for name in ("projects", "history", "cache", "uploads", "exports", "jobs"):
            (self.data / name).mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="render")
        self.cancelled = {}
        self.running = set()
        self.writing_settings = WritingSettings(self.data)
        self.tts = {"provider": os.getenv("AUDIOBOOK_TTS_PROVIDER", "auto")}

    def filename(self, kind, item):
        return self.data / kind / (ident(item) + ".json")

    def project(self, key):
        return json.loads(self.filename("projects", key).read_text(encoding="utf-8"))

    def save_project(self, incoming):
        if not isinstance(incoming, dict):
            raise ValueError("项目格式无效。")
        key = ident(incoming["id"]) if incoming.get("id") else uuid.uuid4().hex
        title = string(incoming.get("title", "未命名有声书"), 300, "标题").strip() or "未命名有声书"
        source = string(incoming.get("text", ""), 4_000_000, "原文")
        cast = incoming.get("cast", {})
        chapters = incoming.get("chapters", [])
        if not isinstance(cast, dict) or len(cast) > 1000 or not isinstance(chapters, list) or len(chapters) > 1000:
            raise ValueError("角色表或章节列表格式无效。")
        clean_cast = {string(k, 120, "角色"): string(v, 150, "声线") for k, v in cast.items()}
        clean_chapters = []
        seen_chapters = set()
        seen_segments = set()
        total_chars = 0
        for chapter in chapters:
            if not isinstance(chapter, dict) or not isinstance(chapter.get("segments"), list):
                raise ValueError("章节格式无效。")
            chapter_id = string(chapter.get("id") or uuid.uuid4().hex, 120, "章节编号")
            if chapter_id in seen_chapters:
                raise ValueError("章节编号不能重复。")
            seen_chapters.add(chapter_id)
            segments = []
            for seg in chapter["segments"]:
                if not isinstance(seg, dict):
                    raise ValueError("文本片段格式无效。")
                sid = string(seg.get("id") or uuid.uuid4().hex, 120, "片段编号")
                if sid in seen_segments:
                    raise ValueError("片段编号不能重复。")
                seen_segments.add(sid)
                spoken = string(seg.get("text", ""), 50_000, "朗读文本")
                total_chars += len(spoken)
                if len(seen_segments) > 20_000 or total_chars > 4_000_000:
                    raise ValueError("文本超过单个项目上限。")
                segments.append({"id": sid, "text": spoken, "speaker": string(seg.get("speaker") or "narrator", 120, "角色"), "voice": string(seg.get("voice") or "", 150, "声线")})
                if seg.get("sound"):
                    segments[-1]["sound"] = sound.segment(seg["sound"])
            clean_chapters.append({"id": chapter_id, "title": string(chapter.get("title") or f"第 {len(clean_chapters) + 1} 章", 300, "章节名"), "segments": segments})
        writing = incoming.get("writing", {})
        if not isinstance(writing, dict) or not isinstance(writing.get("models", {}), dict):
            raise ValueError("创作进度格式无效。")
        clean_writing = {}
        for name in ("premise", "length", "outline", "draft", "review", "revision", "outline_review", "outline_revised"):
            if name in writing:
                clean_writing[name] = string(writing[name], 2_000_000, "创作内容")
        if "collaboration" in writing:
            # Bounded JSON text; the UI re-validates each stored role and
            # renders results as text, never as markup or executable data.
            raw_collab = string(writing["collaboration"], 1_000_000, "协作记录")
            try:
                valid_collab = json.loads(raw_collab)
            except (ValueError, RecursionError):
                raise ValueError("协作记录不是有效 JSON。") from None
            if not isinstance(valid_collab, dict):
                raise ValueError("协作记录必须是对象。")
            clean_writing["collaboration"] = raw_collab
        if "models" in writing:
            clean_writing["models"] = {name: string(writing["models"][name], 240, "阶段模型") for name in ("outline", "draft", "review", "revise", "outline_review", "outline_revise") if name in writing["models"]}
        project = {"id": key, "title": title, "text": source, "cast": clean_cast, "chapters": clean_chapters, "writing": clean_writing}
        if incoming.get("sound"):
            project["sound"] = sound.tracks(incoming["sound"])
        if incoming.get("library"):
            library = incoming["library"]
            if not isinstance(library, dict):
                raise ValueError("项目档案格式无效。")
            project["library"] = {k: string(library[k], 60_000, "项目档案")
                                  for k in ("world", "people", "assets", "notes", "settings") if k in library}

        with self.lock:
            dest = self.filename("projects", key)
            if dest.exists():
                previous = self.project(key)
                if previous == project:
                    return project
                folder = self.data / "history" / key
                folder.mkdir(exist_ok=True)
                revision = uuid.uuid4().hex
                timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                atomic_json(folder / (revision + ".json"), {"id": revision, "saved_at": timestamp, "project": previous})
                files = sorted(folder.glob("*.json"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
                for stale in files[10:]:
                    stale.unlink()
            atomic_json(dest, project)
        return project

    def history(self, key):
        self.project(key)
        folder = self.data / "history" / ident(key)
        with self.lock:
            result = []
            for f in sorted(folder.glob("*.json"), key=lambda path: path.stat().st_mtime_ns, reverse=True):
                info = json.loads(f.read_text(encoding="utf-8"))
                result.append({"id": info["id"], "saved_at": info["saved_at"], "title": info["project"]["title"]})
            return result

    def restore(self, key, revision):
        with self.lock:
            folder = self.data / "history" / ident(key)
            record = json.loads((folder / (ident(revision) + ".json")).read_text(encoding="utf-8"))
            previous = record["project"]
            if previous["id"] != key:
                raise ValueError("版本与项目不匹配。")
            return self.save_project(previous)

    def projects(self):
        out = []
        for path in sorted((self.data / "projects").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                p = self.project(path.stem)
                out.append({"id": p["id"], "title": p["title"]})
            except (OSError, ValueError, KeyError):
                continue
        return out

    def upload(self, obj):
        suffix = Path(string(obj.get("filename", ""), 500, "文件名")).suffix.lower()
        if suffix not in AUDIO_SUFFIXES:
            raise ValueError("请选择常用音频格式，例如 WAV、MP3、M4A 或 FLAC。")
        raw = decoded(obj)
        if not raw:
            raise ValueError("没有收到音频数据。")
        key = uuid.uuid4().hex
        file = self.data / "uploads" / (key + suffix)
        file.write_bytes(raw)
        return key

    def upload_path(self, key):
        paths = list((self.data / "uploads").glob(ident(key) + ".*"))
        if len(paths) != 1 or paths[0].suffix not in AUDIO_SUFFIXES:
            raise ValueError("找不到该音频，请重新上传。")
        return paths[0]

    def job(self, key):
        with self.lock:
            obj = json.loads(self.filename("jobs", key).read_text(encoding="utf-8"))
            if obj["id"] != key:
                raise ValueError("任务记录与编号不匹配。")
            return job_history.decorate(obj, self.data, key in self.running)

    def update(self, key, **changes):
        with self.lock:
            obj = self.job(key)
            obj.update(changes)
            atomic_json(self.filename("jobs", key), obj)
            return obj

    def cancel(self, key):
        with self.lock:
            obj = self.job(key)
            if key in self.cancelled and obj["status"] in ("queued", "running"):
                self.cancelled[key].set()
                return {**obj, "status": "running"}
            return obj

    def hide_job(self, key):
        with self.lock:
            if self.job(key)["status"] in ("queued", "running"):
                raise ValueError("请先取消或完成任务。")
            return self.update(key, hidden=True)

    def schedule(self, title, fmt, chapters, *, imported=False, beds=(), project_id=None, job_title=None):
        if not isinstance(fmt, str) or fmt.lower() not in ("m4b", "wav", "mp3"):
            raise ValueError("请选择 M4B、WAV 或 MP3。")
        fmt = fmt.lower()
        total = sum(len(parts) for name, parts in chapters)
        if not total:
            raise ValueError("没有可导出的音频或文本。")
        with self.lock:
            if len(self.running) >= 8:
                raise ValueError("任务队列已满，请等当前任务结束。")
            key = uuid.uuid4().hex
            signal = threading.Event()
            self.cancelled[key] = signal
            self.running.add(key)
            obj = {"id": key, "status": "queued", "done": 0, "total": total, "error": "", "url": ""}
            obj.update(project_id=project_id, scope="project" if project_id else "standalone",
                       title=job_title or title, format=fmt, created_at=datetime.now(timezone.utc).isoformat())
            atomic_json(self.filename("jobs", key), obj)
            self.pool.submit(self.run, key, signal, title, fmt, chapters, imported, beds)
        return obj

    def run(self, key, signal, title, fmt, chapters, imported, beds):
        done = 0
        try:
            self.update(key, status="running")
            results = []
            for name, parts in chapters:
                files = []
                for part in parts:
                    if signal.is_set():
                        raise InterruptedError()
                    if imported:
                        files.append(part)
                    else:
                        text, voice, settings = part
                        files.append(audio.synthesize(text, voice, self.data / "cache", {**self.tts, **settings}))
                    done += 1
                    self.update(key, done=done)
                if files:
                    results.append((name, files))
            if signal.is_set():
                raise InterruptedError()
            target = self.data / "exports" / (key + "." + fmt)
            audio.export_book(results, target, title, beds=beds)
            if signal.is_set():
                target.unlink(missing_ok=True)
                raise InterruptedError()
            self.update(key, status="complete", url="/media/exports/" + target.name)
        except InterruptedError:
            self.update(key, status="failed", error="任务已取消。再次运行会复用已完成的配音。")
        except Exception as e:
            self.update(key, status="failed", error=str(e) or "音频生成失败。")
        finally:
            with self.lock:
                self.running.discard(key)
                self.cancelled.pop(key, None)

    def render(self, obj):
        project = self.project(obj.get("project_id"))
        cast = project["cast"]
        tracks = sound.tracks(project.get("sound", {}))
        beds = [(self.upload_path(t["clip"]), sound.gain(tracks,k)) for k,t in tracks.items() if k in ("music","ambience") and t.get("clip") and sound.gain(tracks,k)>-120]
        chapters = []
        requested = obj.get("chapter_id")
        if requested is not None:
            string(requested, 120, "章节编号", required=True)
            if not any(ch["id"] == requested for ch in project["chapters"]):
                raise ValueError("当前项目中没有这个章节。")
        for chapter in project["chapters"]:
            if requested is not None and requested != chapter["id"]:
                continue
            parts = []
            for seg in chapter["segments"]:
                voice = seg["voice"] or cast.get(seg["speaker"]) or cast.get("narrator") or "default"
                chunks = list(text_chunks(seg["text"]))
                for i,piece in enumerate(chunks):
                    settings = sound.segment(seg.get("sound", {}))
                    if i: settings.pop("lead", None)
                    if i+1<len(chunks): settings.pop("tail", None)
                    settings["gain"] = sound.gain(tracks,"narration" if seg["speaker"]=="narrator" else "dialogue")
                    parts.append((piece, voice, settings))
                    if len(parts) > 20_000:
                        raise ValueError("单章片段过多。")
            if parts:
                chapters.append((chapter["title"], parts))
        label = chapters[0][0] + " · 章节混音" if requested and chapters else project["title"]
        return self.schedule(project["title"], obj.get("format", "m4b"), chapters, beds=beds,
                             project_id=project["id"], job_title=label)

    def assemble(self, obj):
        title = string(obj.get("title", "有声书"), 300, "标题")
        raw = obj.get("chapters", [])
        if not isinstance(raw, list) or len(raw) > 1000:
            raise ValueError("章节格式无效。")
        chapters = []
        for entry in raw:
            if not isinstance(entry, dict) or not isinstance(entry.get("clips"), list) or len(entry["clips"]) > 1000:
                raise ValueError("音频列表格式无效。")
            files = [self.upload_path(key) for key in entry["clips"]]
            if files:
                chapters.append((string(entry.get("title", "章节"), 300, "章节名"), files))
        return self.schedule(title, obj.get("format", "m4b"), chapters, imported=True)


class Handler(BaseHTTPRequestHandler):
    server_version = "AudioBookStudio/1.1.0"
    protocol_version = "HTTP/1.0"

    def finish_response(self, status, size, kind, extra=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; media-src 'self' blob:; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()

    def json(self, value, status=200):
        locale = ui_locale.language(self.headers.get("Accept-Language"))
        data = json.dumps(ui_locale.localize_response(value, locale), ensure_ascii=False).encode()
        self.finish_response(status, len(data), "application/json; charset=utf-8",
                             (("Content-Language", locale), ("Vary", "Accept-Language")))
        self.wfile.write(data)

    def stream_writing(self, obj, config):
        """Opt-in status events. The normal JSON writing endpoint is unchanged."""
        locale = ui_locale.language(self.headers.get("Accept-Language"))
        self.close_connection = True
        self.finish_response(200, None, "application/x-ndjson; charset=utf-8",
                             (("Connection", "close"), ("Content-Language", locale),
                              ("Vary", "Accept, Accept-Language")))

        def emit(event):
            self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode())
            self.wfile.flush()

        try:
            result = story.write_story(
                obj, config,
                on_stage=lambda stage, chapter: emit({"type": "stage", "stage": stage, "chapter": chapter}),
            )
            emit({"type":"result", "value":ui_locale.localize_response(result, locale)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, RuntimeError) as exc:
            emit({"type":"error", "error":ui_locale.diagnostic(str(exc), locale)})
        except Exception:
            self.log_error("uncaught writing stream error")
            emit({"type":"error", "error":ui_locale.diagnostic("操作失败，请检查安装和本地权限。", locale)})

    def file(self, path, *, download=False):
        with path.open("rb") as r:
            size = os.fstat(r.fileno()).st_size
            kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            if path.suffix == ".m4b":
                kind = "audio/mp4"
            elif path.suffix == ".woff2":
                kind = "font/woff2"
            extra = [("Content-Disposition", f'attachment; filename="audiobook{path.suffix}"')] if download else []
            extra.append(("Accept-Ranges", "bytes"))
            header = self.headers.get("Range")
            if not header:
                self.finish_response(200, size, kind, extra)
                shutil.copyfileobj(r, self.wfile)
                return
            match = re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})", header)
            first, last = -1, -1
            if match and (match[1] or match[2]):
                if match[1]:
                    first = int(match[1])
                    last = min(size - 1, int(match[2])) if match[2] else size - 1
                elif int(match[2]):
                    first, last = max(0, size - int(match[2])), size - 1
            if not 0 <= first <= last < size:
                return self.finish_response(416, 0, kind, [*extra, ("Content-Range", f"bytes */{size}")])
            remaining = last - first + 1
            self.finish_response(206, remaining, kind, [*extra, ("Content-Range", f"bytes {first}-{last}/{size}")])
            r.seek(first)
            while remaining:
                chunk = r.read(min(remaining, 65536))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def limit_host(self):
        host = self.headers.get("Host", "").lower()
        if host not in self.server.allowed_hosts:
            self.json({"error": "仅可从本机访问。"}, 403)
            return False
        origin = self.headers.get("Origin")
        if origin and origin.lower() != f"http://{host}":
            self.json({"error": "禁止跨站请求。"}, 403)
            return False
        return True

    def do_GET(self):
        if not self.limit_host():
            return
        s = self.server.studio
        path = urlsplit(self.path).path
        try:
            if path == "/api/projects":
                return self.json({"projects": s.projects()})
            collection = re.fullmatch(r"/api/projects/([a-f0-9]{32})/jobs", path)
            if collection:
                return self.json({"jobs": job_history.list_jobs(s, "project", collection[1])})
            independent = re.fullmatch(r"/api/job-history/(standalone|legacy)", path)
            if independent:
                return self.json({"jobs": job_history.list_jobs(s, independent[1])})
            history = re.fullmatch(r"/api/projects/([a-f0-9]{32})/history", path)
            if history:
                return self.json({"history": s.history(history[1])})
            if path.startswith("/api/projects/"):
                return self.json({"project": s.project(path.rsplit("/", 1)[-1])})
            if path.startswith("/api/jobs/"):
                return self.json({"job": s.job(path.rsplit("/", 1)[-1])})
            if path == "/api/voices":
                return self.json({"voices": audio.voices(s.tts)})
            if path == "/api/settings/writing":
                return self.json(s.writing_settings.view())
            if path == "/api/config":
                return self.json({"version": "1.1.0", "tts": s.tts["provider"], "qwen3_ready": s.tts["provider"] in ("auto", "qwen3") and audio.qwen3.ready(), "writing": s.writing_settings.view()["ready"], "ffmpeg": bool(shutil.which("ffmpeg"))})
            match = re.fullmatch(r"/media/(cache|exports)/([a-f0-9]{32,64}\.(?:m4b|wav|mp3))", path)
            if match:
                return self.file(s.data / match[1] / match[2], download=match[1] == "exports")
            if path in {"/static/studio-ui-sans.woff2", "/static/OFL-NotoSansSC.txt", "/static/LICENSE-HarmonyOS.txt"}:
                return self.file(STATIC / path.rsplit("/", 1)[1])
            name = "index.html" if path == "/" else path.removeprefix("/static/").lstrip("/")
            if re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:html|js|css|svg|ico)", name):
                return self.file(STATIC / name)
            self.json({"error": "页面不存在。"}, 404)
        except FileNotFoundError:
            self.json({"error": "没有找到该文件或项目。"}, 404)
        except (ValueError, RuntimeError) as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_POST(self):
        if not self.limit_host():
            return
        if self.headers.get_content_type() != "application/json":
            return self.json({"error": "只接受 JSON 请求。"}, 415)
        try:
            count = int(self.headers.get("Content-Length", "0"))
            if not 0 < count <= MAX_BODY:
                return self.json({"error": "请求过大或为空。单文件上传上限约 26 MiB。"}, 413)
            obj = json.loads(self.rfile.read(count))
            if not isinstance(obj, dict):
                raise ValueError("请求格式无效。")
            s = self.server.studio
            path = urlsplit(self.path).path
            if path in {"/api/settings/writing", "/api/settings/writing/test"}:
                origin = self.headers.get("Origin", "").lower()
                if (origin != "http://" + self.headers.get("Host", "").lower()
                        or self.headers.get("X-Studio-Settings") != "1"):
                    return self.json({"error":"请从本机工作台的模型设置操作。"}, 403)
                if path.endswith("/test"):
                    if obj:
                        raise ValueError("连接测试不接受自定义文字。")
                    return self.json(s.writing_settings.test())
                return self.json(s.writing_settings.save(obj))
            if path == "/api/import":
                return self.json({"text": story.import_book(string(obj.get("filename", ""), 500, "文件名"), decoded(obj))})
            if path == "/api/split":
                chapters = story.split_chapters(string(obj.get("text", ""), 4_000_000, "原文", required=True))
                if len(chapters) > 1000 or sum(len(c["segments"]) for c in chapters) > 20_000:
                    raise ValueError("拆章结果超过单项目容量（1,000 章或 20,000 段），请先把原文分卷。")
                return self.json({"chapters": chapters})
            if path == "/api/project":
                return self.json({"project": s.save_project(obj.get("project"))})
            if path == "/api/restore":
                return self.json({"project": s.restore(obj.get("project_id"), obj.get("revision_id"))})
            if path == "/api/cast":
                return self.json(story.suggest_cast(obj.get("chapters"), s.writing_settings.current()))
            if path == "/api/write":
                if "synopsis" not in obj and "premise" in obj:
                    obj["synopsis"] = obj.pop("premise")
                config = s.writing_settings.current()
                if obj.get("stage") == "full" and self.headers.get("Accept") == "application/x-ndjson":
                    return self.stream_writing(obj, config)
                return self.json(story.write_story(obj, config))
            if path == "/api/preview":
                text = string(obj.get("text", ""), 800, "试听文本", required=True)
                voice = string(obj.get("voice") or "default", 150, "声线")
                settings = sound.segment(obj.get("sound", {}))
                settings["gain"] = sound.number(obj.get("gain",0), -120, 6, "声轨增益")
                clip = audio.synthesize(text, voice, s.data / "cache", {**s.tts, **settings})
                return self.json({"url": "/media/cache/" + clip.name, **audio.peaks(clip)})
            if path == "/api/render":
                return self.json({"job": s.render(obj)})
            if path == "/api/track-info":
                return self.json(audio.asset_peaks(s.upload_path(obj.get("clip"))))
            if path == "/api/audio-upload":
                return self.json({"clip": s.upload(obj)})
            if path == "/api/assemble":
                return self.json({"job": s.assemble(obj)})
            hide = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/hide", path)
            if hide:
                return self.json({"job": s.hide_job(hide[1])})
            match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})/cancel", path)
            if match:
                return self.json({"job": s.cancel(match[1])})
            self.json({"error": "接口不存在。"}, 404)
        except FileNotFoundError:
            self.json({"error": "没有找到该文件或项目。"}, 404)
        except (ValueError, RuntimeError, UnicodeDecodeError) as e:
            self.json({"error": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            self.log_error("uncaught request error")
            self.json({"error": "操作失败，请检查安装和本地权限。"}, 500)


def serve(data, port):
    app = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    app.studio = Studio(data)
    port = app.server_port
    app.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    return app


def main():
    parser = argparse.ArgumentParser(description="Audio Book Studio 1.0.0")
    parser.add_argument("--data", type=Path, default=Path(os.getenv("AUDIOBOOK_DATA", str(Path.home() / ".audiobook-studio"))))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    with serve(args.data, args.port) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        print(url, flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with server.studio.lock:
                for signal in server.studio.cancelled.values():
                    signal.set()
            server.studio.pool.shutdown(wait=True, cancel_futures=True)


if __name__ == "__main__":
    main()
