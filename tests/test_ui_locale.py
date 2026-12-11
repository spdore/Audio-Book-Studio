import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from studio.server import serve
from studio.ui_locale import diagnostic, language, localize_response


class LocaleTests(unittest.TestCase):
    def test_negotiation(self):
        for header, expected in (
            (None, "zh"), ("*", "zh"), ("en-US", "en"), ("zh-Hant, en;q=0.7", "zh"),
            ("zh;q=0.4, fr, en-GB;q=0.9", "en"), ("en;q=0, zh;q=0.5", "zh"),
            ("en;q=invalid", "zh"), ("en;q=0.6,zh;q=0.6", "en"),
        ):
            with self.subTest(header=header):
                self.assertEqual(language(header), expected)

    def test_data_and_provider_content_unchanged(self):
        error = "没有收到音频数据。"
        payload = {"error": error, "job": {"title":error, "error":error, "status":"failed"},
                   "jobs":[{"error":error,"title":error}], "text":error,
                   "project":{"error":error, "cast":{error:error}}, "review":error,
                   "history":[{"error":error}], "models":{"draft":error}}
        before = copy.deepcopy(payload)
        result = localize_response(payload, "en")
        self.assertEqual(result["error"], "No audio data received.")
        self.assertEqual(result["job"]["error"], result["jobs"][0]["error"])
        self.assertEqual(result["job"]["title"], error)
        for key in ("project", "text", "review", "history", "models"):
            self.assertEqual(result[key], before[key])
        self.assertEqual(payload, before)

    def test_messages(self):
        self.assertEqual(diagnostic("原文不能为空且长度不能超过 10 个字符。", "en"),
                         "Source text is required and must not exceed 10 characters.")
        self.assertIn("503", diagnostic("写作服务返回 HTTP 503；请检查配置。未自动重试。", "en"))
        self.assertIn("未安装", diagnostic("Offline voice is not installed: example", "zh"))
        self.assertIn("Qwen3", diagnostic("Qwen3-TTS 未能完成这段朗读，请缩短段落后再试。", "en"))
        self.assertEqual(diagnostic("provider: failure #78", "en"), "provider: failure #78")

    def test_http_responses_by_language(self):
        with tempfile.TemporaryDirectory() as d:
            server = serve(Path(d), 0)
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                for header, expected in (("en-US","No audio data received."), ("zh-CN","没有收到音频数据。")):
                    req = Request(base+"/api/audio-upload", b'{"filename":"x.mp3","data":""}',
                                  {"Content-Type":"application/json", "Accept-Language":header})
                    with self.assertRaises(HTTPError) as caught:
                        urlopen(req, timeout=3)
                    with caught.exception as response:
                        self.assertEqual(response.code, 400)
                        self.assertEqual(response.headers["Content-Language"], header[:2])
                        self.assertEqual(json.load(response)["error"], expected)
            finally:
                server.shutdown()
                worker.join()
                server.server_close()
                server.studio.pool.shutdown()
