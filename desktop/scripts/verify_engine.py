"""Smoke-test the actual packaged executable, independent of repository CWD."""
import argparse
import base64
import contextlib
import json
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request


def check(value, label):
    if not value:
        raise RuntimeError(label)


@contextlib.contextmanager
def running(engine, work, port):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("STORY_", "AUDIOBOOK_TTS_", "AUDIOBOOK_QWEN3_", "PYTHONPATH"))}
    env.update(STUDIO_DESKTOP_PARENT_PIPE="1", AUDIOBOOK_TTS_PROVIDER="flite")
    with tempfile.TemporaryFile() as logs:
        proc = subprocess.Popen([str(engine), "--data", str(work / "测试 Book"), "--port", str(port), "--no-browser"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=logs, cwd=work, env=env)
        line = queue.Queue()
        threading.Thread(target=lambda: line.put(proc.stdout.readline()), daemon=True).start()
        try:
            started = line.get(timeout=35).decode("ascii").strip()
            check(re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]*", started), "bad startup handshake")
            yield started
        finally:
            proc.stdin.close()  # mirrors host quit or crash
            try:
                code = proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise RuntimeError("engine survived closed host pipe")
            finally:
                proc.stdout.close()
            if code:
                logs.seek(0)
                raise RuntimeError(f"engine exited {code}: {logs.read()[-2000:]!r}")


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("engine", type=Path)
    arg.add_argument("--audio", action="store_true", help="require ffmpeg with Flite, AAC and ffprobe")
    args = arg.parse_args()
    engine = args.engine.resolve(strict=True)
    http = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback only
    def req(path, payload=None, raw=False):
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
        with http.open(request, timeout=25) as response:
            result = response.read()
        return result if raw else json.loads(result)

    with tempfile.TemporaryDirectory(prefix="studio desktop test ") as tmp:
        work = Path(tmp)
        with running(engine, work, 0) as base:
            check(b"<!doctype html" in req("/", raw=True).lower(), "missing UI")
            for asset in ("app.js", "window.css", "studio-icons.svg", "OFL-NotoSansSC.txt"):
                check(len(req("/static/" + asset, raw=True)) > 10, "missing " + asset)
            check(req("/static/studio-ui-sans.woff2", raw=True)[:4] == b"wOF2", "font missing")
            text = "第一章 测试\nThe clock was silent."
            obj = req("/api/import", {"filename":"test.txt", "data":base64.b64encode(text.encode()).decode()})
            check(obj["text"] == text, "import mismatch")
            chapters = req("/api/split", {"text":text})["chapters"]
            book = req("/api/project", {"project":{"title":"桌面验收","text":text,
                       "chapters":chapters,"cast":{"narrator":"flite:slt"}}})["project"]
            key = book["id"]
            if args.audio:
                job = req("/api/render", {"project_id":key, "format":"m4b"})["job"]
                for _ in range(240):
                    job = req("/api/jobs/" + job["id"])["job"]
                    if job["status"] in ("complete", "failed"):
                        break
                    time.sleep(.25)
                check(job["status"] == "complete", repr(job))
                out = work / "result.m4b"
                out.write_bytes(req(job["url"], raw=True))
                metadata = subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_chapters",
                                                    "-show_format","-of","json",str(out)])
                meta = json.loads(metadata)
                check(any(s["codec_name"] == "aac" for s in meta["streams"]), "missing AAC track")
                check(float(meta["format"]["duration"]) > .5, "unexpectedly short audio")
                check(meta["chapters"][0]["tags"]["title"] == chapters[0]["title"], "chapter mismatch")
                print("PASS: real local Flite → AAC/M4B, chapter marker and duration")
            port = int(base.rsplit(":", 1)[1])
        with socket.socket() as s:
            check(s.connect_ex(("127.0.0.1", port)) != 0, "orphan listener")
        with running(engine, work, port) as base:
            check(req("/api/projects/" + key)["project"]["text"] == text, "failed reopen")
    print("PASS: frozen entry point / UI assets / real TXT import, split, save / pipe shutdown / same-port reopen")


if __name__ == "__main__":
    main()
