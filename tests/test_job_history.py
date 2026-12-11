"""Persisted ownership, local-only legacy recovery, and restart semantics."""
from pathlib import Path
import tempfile
import unittest
import uuid
from unittest.mock import patch
from studio.server import Studio, atomic_json
from studio.job_history import list_jobs


class JobHistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.s = Studio(self.root)
        self.addCleanup(self.s.pool.shutdown)
        self.a, self.b = [self.s.save_project({"title":"Same book", "chapters":[]})["id"] for _ in range(2)]

    def record(self, **extras):
        key = uuid.uuid4().hex
        obj = dict(id=key, status="complete", done=1, total=1, error="", url=f"/media/exports/{key}.wav")
        obj.update(extras)
        atomic_json(self.s.filename("jobs", key),obj)
        (self.root / "exports" / (key+".wav")).write_bytes(b"fixture")
        return key

    def test_never_guess_project_for_legacy_downloads(self):
        old = self.record(title="Same book")
        owned = self.record(project_id=self.a)
        standalone = self.record(scope="standalone")
        self.assertEqual([x["id"] for x in list_jobs(self.s,"project",self.a)], [owned])
        self.assertEqual(list_jobs(self.s,"project",self.b), [])
        self.assertEqual([x["id"] for x in list_jobs(self.s,"standalone")], [standalone])
        legacy, = list_jobs(self.s,"legacy")
        self.assertEqual((legacy["id"],legacy["format"],legacy["url"]), (old,"wav",f"/media/exports/{old}.wav"))
        self.s.hide_job(old)
        self.assertFalse(list_jobs(self.s,"legacy"))
        self.assertTrue((self.root/"exports"/(old+".wav")).is_file())

    def test_restart_honest_and_missing_artifacts(self):
        pending=self.record(status="queued", project_id=self.a)
        missing=self.record(project_id=self.a)
        valid=self.record(project_id=self.a)
        (self.root/"exports"/(missing+".wav")).unlink()
        (self.root/"jobs"/("e"*32+".json")).write_bytes(b"broken")
        s2=Studio(self.root)
        self.addCleanup(s2.pool.shutdown)
        rows={j["id"]:j for j in list_jobs(s2,"project",self.a)}
        self.assertEqual(rows[valid]["status"],"complete")
        self.assertIn("上次运行已中断",rows[pending]["error"])
        self.assertIn("不存在",rows[missing]["error"])
        for key in (pending,missing):
            self.assertEqual((rows[key]["status"],rows[key]["url"]),("failed",""))

    def test_new_submissions_are_owned_before_worker_starts(self):
        ch={"id":"c","title":"Chapter A","segments":[{"id":"s","text":"Test","speaker":"narrator","voice":""}]}
        self.s.save_project({"title":"My Album","id":self.a,"chapters":[ch]})
        with patch.object(self.s.pool,"submit"):  # no render process needed for metadata contract
            full=self.s.render({"project_id":self.a})
            clip=self.s.render({"project_id":self.a,"chapter_id":"c","format":"wav"})
            solo=self.s.schedule("Solo","wav",[("A",["one.wav"])],imported=True)
        self.assertEqual((full["title"],full["format"],full["scope"],full["project_id"]),("My Album","m4b","project",self.a))
        self.assertEqual((clip["scope"],clip["title"]),("project","Chapter A · 章节混音"))
        self.assertEqual((solo["scope"],solo["project_id"]),("standalone",None))
        self.assertTrue(full["created_at"])
        self.assertEqual(self.s.job(full["id"])["status"],"queued")
        with self.assertRaises(ValueError):
            self.s.hide_job(full["id"])
