from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from studio.server import serve


class ServerFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.patch = patch.dict(os.environ, {"AUDIOBOOK_TTS_PROVIDER": "auto"})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.launch()
        self.addCleanup(self.stop)

    def launch(self):
        self.server = serve(self.data, 0)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.server.studio.pool.shutdown()

    def api(self, route, body=None, headers=None):
        request = urllib.request.Request(self.url + route, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json", **(headers or {})})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    def wait_job(self, key):
        for _ in range(250):
            job = self.api("/api/jobs/" + key)["job"]
            if job["status"] not in ("queued", "running"):
                self.assertEqual(job["status"], "complete", job)
                return job
            time.sleep(0.08)
        self.fail("音频任务未完成")

    def probe(self, url):
        with urllib.request.urlopen(self.url + url, timeout=10) as response:
            data = response.read()
        dst = self.data / ("probe" + Path(url).suffix)
        dst.write_bytes(data)
        out = subprocess.check_output(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-show_chapters", "-of", "json", str(dst)])
        return json.loads(out)

    def test_cross_origin_denied(self):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.api("/api/project", {"project": {}}, {"Origin": "https://example.org"})
        self.assertEqual(c.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.api("/api/projects", headers={"Host": "outside.example"})
        self.assertEqual(c.exception.code, 403)

    def test_open_index_and_import_persist(self):
        with urllib.request.urlopen(self.url, timeout=10) as response:
            self.assertIn("html", response.headers["Content-Type"])
            self.assertGreater(len(response.read()), 100)
        sample = "Chapter 1 The Gate\nAlice: Hello there.\n\nChapter 2 The Bridge\nBob: Good night.\n"
        imported = self.api("/api/import", {"filename":"original.txt","data":base64.b64encode(sample.encode()).decode()})
        chapters = self.api("/api/split", {"text": imported["text"]})["chapters"]
        self.assertEqual(len(chapters), 2, chapters)
        saved = self.api("/api/project", {"project":{"title":"The Lantern","text":sample,"chapters":chapters,"cast":{},"library":{"settings":"城市钟楼的规则","unknown":"discard"}}})["project"]
        self.assertEqual(saved["library"], {"settings": "城市钟楼的规则"})
        self.stop()
        self.launch()
        self.assertEqual(self.api("/api/projects/" + saved["id"])["project"], saved)

    def test_history_can_restore_detached_writing_artifacts(self):
        original = self.api("/api/project", {"project":{"title":"First","writing":{"draft":"Revision 1"}}})["project"]
        edited = {**original, "title":"Second", "writing":{"draft":"Revision 2"}}
        self.api("/api/project", {"project": edited})
        history = self.api("/api/projects/" + original["id"] + "/history")["history"]
        self.assertEqual(len(history), 1)
        got = self.api("/api/restore", {"project_id":original["id"],"revision_id":history[0]["id"]})["project"]
        self.assertEqual(got, original)
        history2 = self.api("/api/projects/" + original["id"] + "/history")["history"]
        self.assertEqual(history2[0]["title"], "Second")

    def test_split_refuses_unsaveable_size_up_front(self):
        chapters = [{"segments": []}] * 1001
        with patch("studio.story.split_chapters", return_value=chapters):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.api("/api/split", {"text": "A book"})
        self.assertEqual(error.exception.code, 400)
        self.assertIn("分卷", error.exception.read().decode())

    def test_interrupted_job_is_not_stuck_after_restart(self):
        from studio.server import atomic_json
        key = "a" * 32
        atomic_json(self.server.studio.filename("jobs", key), {
            "id": key, "status": "running", "done": 1, "total": 2, "error": "", "url": "",
        })
        result = self.api("/api/jobs/" + key)["job"]
        self.assertEqual(result["status"], "failed")
        self.assertIn("中断", result["error"])
        self.assertEqual(result["done"], 1)

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe required")
    def test_real_speech_export_cache_and_independent_audio_import(self):
        voices = self.api("/api/voices")["voices"]
        english = [v["id"] for v in voices if v["id"].startswith("flite:")]
        if len(english) < 2:
            self.skipTest("Two Flite voices required for this real offline test")
        project = {"title":"The Lantern","text":"","cast":{"narrator":english[0],"Alice":english[1]},"chapters":[
            {"title":"The Gate","segments":[{"text":"Hello, traveller.","speaker":"narrator"},{"text":"Hello, traveller.","speaker":"Alice"}]},
            {"title":"The Bridge","segments":[{"text":"The bridge is quiet.","speaker":"narrator"}]}
        ]}
        saved = self.api("/api/project", {"project":project})["project"]
        first = self.wait_job(self.api("/api/render", {"project_id":saved["id"],"format":"m4b"})["job"]["id"])
        self.assertEqual(first["done"], 3)
        req = urllib.request.Request(self.url + first["url"], headers={"Range": "bytes=0-9"})
        with urllib.request.urlopen(req, timeout=10) as partial:
            self.assertEqual(partial.status, 206)
            self.assertEqual(len(partial.read()), 10)
        data = self.probe(first["url"])
        self.assertEqual(data["streams"][0]["codec_name"], "aac")
        self.assertEqual([c["tags"]["title"] for c in data["chapters"]], ["The Gate", "The Bridge"])
        before = {p.name:p.stat().st_mtime_ns for p in (self.data/"cache").glob("*.wav")}
        self.assertEqual(len(before), 3)
        saved["chapters"][1]["segments"][0]["text"] = "The bridge is empty."
        self.api("/api/project", {"project":saved})
        self.wait_job(self.api("/api/render", {"project_id":saved["id"],"format":"wav"})["job"]["id"])
        after = {p.name:p.stat().st_mtime_ns for p in (self.data/"cache").glob("*.wav")}
        self.assertEqual(len(after), 4)
        self.assertEqual({k:after[k] for k in before}, before)
        p = next(iter((self.data/"cache").glob("*.wav")))
        clip = self.api("/api/audio-upload", {"filename":"voice.wav","data":base64.b64encode(p.read_bytes()).decode()})["clip"]
        job = self.wait_job(self.api("/api/assemble", {"title":"Import Only","chapters":[{"title":"Existing","clips":[clip]}],"format":"m4b"})["job"]["id"])
        self.assertEqual(self.probe(job["url"])["chapters"][0]["tags"]["title"], "Existing")


if __name__ == "__main__":
    unittest.main()
