"""Writing setup: redacted metadata, no automatic requests, explicit local test only."""
import http.client
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from studio.server import serve
from studio.settings import WritingSettings
from studio import story


class SettingsTests(TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name)
        self.s = WritingSettings(self.path)
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_redaction_permissions_and_reload(self):
        with patch.object(story, "_complete") as call:
            cfg = {"base_url":"http://127.0.0.1:8679/v1", "model":"local", "api_key":"private-test-value"}
            view = self.s.save(cfg)
            self.assertNotIn("private-test-value", json.dumps(view))
            self.assertTrue(view["has_key"])
            self.assertEqual((self.s.path.stat().st_mode & 0o777), 0o600)
            reopened = WritingSettings(self.path)
            reopened.save({"base_url":cfg["base_url"],"model":"local-two"})
            self.assertEqual(reopened.current()["api_key"], "private-test-value")
            reopened.save({"base_url":"http://127.0.0.1:8680/v1","model":"local-two"})
            self.assertEqual(reopened.current()["api_key"], "")
            call.assert_not_called()

    def test_environment_fallback_is_all_or_nothing(self):
        os.environ.update(STORY_BASE_URL="https://writing.invalid/v1",STORY_MODEL="env",STORY_API_KEY="environment-value")
        self.assertEqual(self.s.view()["source"],"environment")
        with self.assertRaises(ValueError):
            self.s.save({"base_url":"https://other.invalid/v1","model":"new"})
        self.s.save({"base_url":"http://127.0.0.1:4321/v1","model":"local"})
        self.assertEqual(story._provider(self.s.current())[1],"")
        self.assertEqual(self.s.save({"reset":True})["source"],"environment")
        self.assertFalse(self.s.path.exists())
        os.environ["STORY_BASE_URL"]="https://secret:pw@writing.invalid/v1?token=hidden"
        self.assertEqual(self.s.view()["base_url"],"")
        self.assertFalse(self.s.view()["ready"])

    def test_invalid_values_do_not_modify_previous_file(self):
        self.s.save({"base_url":"http://localhost:6501","model":"local"})
        before=self.s.path.read_bytes()
        for url in ("http://example.com", "https://h.invalid:abc/v1", "https://a.invalid/v1?token=abcd",
                    "https://u:p@h.invalid/v1", "https://a.invalid/a\\x00", "https://h.invalid/v1#k"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.s.save({"base_url":url,"model":"m","api_key":"k"})
        self.assertEqual(before, self.s.path.read_bytes())

    def test_localhost_http_contract_and_bounded_diagnostic(self):
        calls=[]
        class Fake(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(inner):
                calls.append((inner.path,inner.headers.get("Authorization"),json.loads(inner.rfile.read(int(inner.headers["Content-Length"])))))
                body=b'{"choices":[{"message":{"content":"OK"}}]}'
                inner.send_response(200);inner.send_header("Content-Length",str(len(body)));inner.end_headers();inner.wfile.write(body)
        provider=ThreadingHTTPServer(("127.0.0.1",0),Fake)
        app=serve(self.path,0)
        for srv in (provider,app):
            Thread(target=srv.serve_forever,daemon=True).start()
            self.addCleanup(srv.server_close);self.addCleanup(srv.shutdown)
        self.addCleanup(app.studio.pool.shutdown)
        host=f'127.0.0.1:{app.server_port}'; addr=f'http://127.0.0.1:{provider.server_port}'
        headers={"Content-Type":"application/json","X-Studio-Settings":"1","Origin":f'http://{host}'}
        def req(path,body=None,h=None):
            con=http.client.HTTPConnection(host,timeout=7)
            try:
                con.request("GET" if body is None else "POST",path,body=None if body is None else json.dumps(body),headers=h if h is not None else headers)
                res=con.getresponse();return res.status,json.loads(res.read())
            finally:con.close()
        endpoint="/api/settings/writing"
        data={"base_url":addr,"model":"fixture","api_key":"fixture-only"}
        for removed in ("Origin","X-Studio-Settings"):
            self.assertEqual(req(endpoint,data,{k:v for k,v in headers.items() if k!=removed})[0],403)
        self.assertEqual(req(endpoint,data,{**headers,"Origin":"https://elsewhere.invalid"})[0],403)
        self.assertEqual(req(endpoint,data,{**headers,"Content-Type":"text/plain"})[0],415)
        self.assertEqual(req(endpoint,data)[0],200)
        self.assertEqual(req("/api/config")[1]["writing"],True)
        self.assertNotIn("fixture-only",json.dumps(req(endpoint)))
        self.assertEqual(calls,[])
        self.assertEqual(req(endpoint+"/test",{"messages":[{"content":"manuscript"}]})[0],400)
        with patch.dict(os.environ,{"http_proxy":"http://127.0.0.1:1","no_proxy":""}):
            self.assertEqual(req(endpoint+"/test",{})[0],200)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0],('/v1/chat/completions','Bearer fixture-only',{'model':'fixture','messages':[{'role':'user','content':'Reply OK.'}],'stream':False,'max_tokens':16}))
