"""Offline regression tests: every writing provider response is a local fixture."""
from io import BytesIO
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

from studio import story

CONFIG = {"base_url": "http://127.0.0.1:1234/v1", "model": "local-base"}
CONTAINER = '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>'
OPF = """<package xmlns="http://www.idpf.org/2007/opf">
<manifest><item id="a" href="chapter%201.xhtml" media-type="application/xhtml+xml"/>
<item id="b" href="chapter%202.xhtml" media-type="application/xhtml+xml"/>
<item id="c" href="nav.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="b"/><itemref idref="a"/><itemref idref="c" linear="no"/></spine></package>"""


def epub(opf=OPF, container=CONTAINER):
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for name, body in (
            ("META-INF/container.xml", container),
            ("OEBPS/book.opf", opf),
            ("OEBPS/chapter 1.xhtml", "<html><body><p>雪夜。</p></body></html>"),
            ("OEBPS/chapter 2.xhtml", "<html><head><title>omit</title></head><body><h1>河灯</h1><p>【秦】你看。</p><script>omit</script></body></html>"),
            ("OEBPS/nav.xhtml", "<p>omit</p>"),
        ):
            z.writestr(name, body)
    return stream.getvalue()


class ImportTests(unittest.TestCase):
    def test_bom_crlf_gb_and_markdown(self):
        self.assertEqual(story.import_book("novel.MD", "\ufeff# 终章\r\na".encode()), "# 终章\na")
        self.assertEqual(story.import_book("book.txt", "第十章　夜车".encode("gb18030")), "第十章　夜车")

    def test_reading_order_and_content(self):
        text = story.import_book("pair.epub", epub())
        chapters = story.split_chapters(text)
        self.assertNotIn("omit", text)
        self.assertEqual([c["title"] for c in chapters], ["河灯", "第2节"])
        self.assertEqual(chapters[0]["segments"][0]["speaker"], "秦")
        self.assertEqual(chapters[1]["segments"][0]["text"], "雪夜。")

    def test_invalid_inputs(self):
        for name, body in [("x.epub", b"garbage"), ("x.exe", b"code"), ("x.txt", b"good\0bad"),
                           ("x.txt", b" \n"), ("x.epub", epub(OPF.replace('href="chapter%201.xhtml"', 'href="/etc/passwd"'))),
                           ("x.epub", epub(OPF.replace('idref="a"', 'idref="missing"'))),
                           ("x.epub", epub(container="<!DOCTYPE e [<!ENTITY x 'no'>]>"+CONTAINER))]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                story.import_book(name, body)

    def test_roles_and_unknown_dialogue(self):
        text = "第十一章 骤雨\n旁白：一盏灯。\n林：“下雨了。”\n“是吗？”\n\nChapter II: Return\n[Lee] Hello.\n[旁白] End.\n时间：天亮。"
        chapters = story.split_chapters(text)
        self.assertEqual(len(chapters), 2)
        a, b = [c["segments"] for c in chapters]
        self.assertEqual([(x["speaker"], x["text"]) for x in a],
                         [("narrator", "一盏灯。"), ("林", "“下雨了。”"), ("unknown", "“是吗？”")])
        self.assertEqual([x["speaker"] for x in b], ["Lee", "narrator", "narrator"])
        self.assertTrue(all(x["voice"] == "" for x in a + b))
        self.assertEqual(chapters, story.split_chapters(text))

    def test_long_content_preserved_and_distinct_ids(self):
        raw = "天" * 9031
        text = "开始。\n开始。\n# 一\n" + raw
        a, b = story.split_chapters(text)
        self.assertNotEqual(a["segments"][0]["id"], a["segments"][1]["id"])
        self.assertEqual("".join(s["text"] for s in b["segments"]), raw)
        self.assertTrue(all(len(s["text"]) <= 800 for s in b["segments"]))


class WritingTests(unittest.TestCase):
    def test_independent_stage(self):
        with patch.object(story, "_complete", return_value="审稿意见") as fake:
            result = story.write_story({"stage":"review", "draft":"独立导入的正文",
                                        "models":{"review":"critic"}}, CONFIG)
        self.assertEqual(result["text"], "审稿意见")
        self.assertEqual(fake.call_args.args[2], "critic")
        self.assertIn("独立导入的正文", fake.call_args.args[3][1]["content"])

    def test_full_writing_routes_and_continuity(self):
        outputs = ["原大纲", "大纲批注", "修订大纲", "初稿一", "意见一", "定稿一",
                   "初稿二", "意见二", "定稿二"]
        with patch.object(story, "_complete", side_effect=outputs) as fake:
            result = story.write_story({"stage":"full", "synopsis":"雨夜",
                                        "length":"medium", "chapter_count":2,
                                        "models":{"outline":"planner","review":"critic","revise":"editor"}}, CONFIG)
        self.assertEqual([c.args[2] for c in fake.call_args_list],
                         ["planner","critic","editor","local-base","critic","editor","local-base","critic","editor"])
        self.assertIn("定稿一", fake.call_args_list[6].args[3][1]["content"])
        self.assertEqual(result["text"], "第1章\n定稿一\n\n第2章\n定稿二")
        self.assertEqual(result["outline_review"], "大纲批注")
        self.assertEqual(result["outline"], "修订大纲")
        self.assertEqual(len(result["history"]), 9)

    def test_unconfigured_and_invalid_requests_do_not_call_model(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(story, "_complete") as fake:
            for payload, config in [
                ({"stage":"outline", "synopsis":"hi"}, {}),
                ({"stage":"review", "draft":""}, CONFIG),
                ({"stage":"full", "synopsis":"x", "chapter_count":0}, CONFIG),
                ({"stage":"outline", "synopsis":"hi"}, dict(CONFIG, base_url="http://not-local.test/v1")),
                ({"stage":"outline", "synopsis":"hi", "base_url":"https://untrusted.test", "api_key":"untrusted"}, {}),
            ]:
                with self.subTest(payload=payload), self.assertRaises(ValueError):
                    story.write_story(payload, config)
            fake.assert_not_called()

    def test_partial_full_result_preserves_completed_stages(self):
        outputs = ["outline", "outline-review", "new-outline", "draft1", "review1", "final1",
                   "draft2", ValueError("private provider text")]
        with patch.object(story, "_complete", side_effect=outputs) as fake:
            result = story.write_story({"stage":"full", "synopsis":"plot", "chapter_count":2}, CONFIG)
        self.assertTrue(result["partial"])
        self.assertEqual((result["failed_stage"], result["failed_chapter"], result["completed_chapters"]), ("review",2,1))
        self.assertEqual(result["pending_chapter"], {"index":2,"draft":"draft2","review":""})
        self.assertIn("draft2", result["draft"])
        self.assertEqual(result["text"], "第1章\nfinal1")
        self.assertNotIn("private provider text", json.dumps(result))
        self.assertEqual(len(result["history"]), 7)
        self.assertEqual(fake.call_count, 8)
        with patch.object(story, "_complete", side_effect=ValueError("failed")):
            empty = story.write_story({"stage":"full", "synopsis":"plot"}, CONFIG)
        self.assertEqual((empty["partial"], empty["text"], empty["history"]), (True,"",[]))

    def test_wire_contract_and_content_parts(self):
        body = {"choices":[{"message":{"content":[{"type":"text","text":"输出"}]},"finish_reason":"stop"}]}
        with patch("urllib.request.build_opener") as factory:
            factory.return_value.open.return_value = BytesIO(json.dumps(body).encode("utf-8"))
            result = story.write_story({"stage":"outline", "synopsis":"一只猫"}, CONFIG)
        request = factory.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:1234/v1/chat/completions")
        self.assertEqual(json.loads(request.data)["messages"][0]["role"], "system")
        self.assertEqual(result["outline"], "输出")

    def test_provider_errors_and_truncation(self):
        bodies = [b"{}",b"not json",b'{"choices":[{"finish_reason":"length","message":{"content":"partial"}}]}']
        for body in bodies:
            with patch("urllib.request.build_opener") as factory:
                factory.return_value.open.return_value = BytesIO(body)
                with self.assertRaises(ValueError):
                    story.write_story({"stage":"outline","synopsis":"hi"}, CONFIG)
        with patch("urllib.request.build_opener") as factory:
            factory.return_value.open.side_effect = HTTPError("unused", 401, "bad123", {}, None)
            with self.assertRaisesRegex(ValueError, "401") as ctx:
                story.write_story({"stage":"outline","synopsis":"hi"}, CONFIG)
            self.assertNotIn("bad123", str(ctx.exception))
            self.assertEqual(factory.return_value.open.call_count, 1)


class CastTests(unittest.TestCase):
    def setUp(self):
        self.ch = story.split_chapters("第一章 灯\n姚晨说：“到了。”她停了一下。\n【姚晨】回家吧。\n“好呀。”")
        self.rows = self.ch[0]["segments"]
        self.unknown = [s["id"] for s in self.rows if s["speaker"] == "unknown"]

    def test_explicit_and_unlabeled_spans(self):
        self.assertEqual([s["speaker"] for s in self.rows],
                         ["narrator", "unknown", "narrator", "姚晨", "unknown"])
        self.assertEqual(self.rows[0]["text"], "姚晨说：")
        before = json.dumps(self.ch)
        reply = {"assignments":[{"id":self.unknown[0],"speaker":"姚晨"}]}
        with patch.object(story, "_complete", return_value=json.dumps(reply)) as provider:
            self.assertEqual(story.suggest_cast(self.ch, dict(CONFIG, models={"cast":"director"})), reply)
        self.assertEqual(json.dumps(self.ch), before)
        self.assertEqual(provider.call_args.args[2], "director")
        self.assertIn("姚晨说", provider.call_args.args[3][1]["content"])

    def test_invalid_output_cannot_modify_text_or_known_roles(self):
        for recs in [[{"id":"not-an-id","speaker":"X"}],
                     [{"id":self.rows[0]["id"],"speaker":"X"}],
                     [{"id":self.unknown[0],"speaker":"X","text":"injected rewrite"}],
                     [{"id":self.unknown[0],"speaker":"X"}]*2]:
            with self.subTest(recs=recs), patch.object(story, "_complete", return_value=json.dumps({"assignments":recs})):
                with self.assertRaises(ValueError):
                    story.suggest_cast(self.ch, CONFIG)

    def test_no_unresolved_no_provider_call_and_abstention(self):
        with patch.object(story, "_complete") as provider:
            self.assertEqual(story.suggest_cast(story.split_chapters("【鹭】再见。")), {"assignments":[]})
            with self.assertRaisesRegex(ValueError, "80"):
                story.suggest_cast(story.split_chapters("“再见。”\n"*81), CONFIG)
            provider.assert_not_called()
        reply = {"assignments":[{"id":self.unknown[0],"speaker":None}]}
        with patch.object(story, "_complete", return_value=json.dumps(reply)):
            self.assertEqual(story.suggest_cast(self.ch, CONFIG), {"assignments": []})


if __name__ == "__main__":
    unittest.main()
