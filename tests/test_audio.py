"""Offline-first audio regressions. The local speech and ffprobe tests use real tools."""
import io
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from studio import audio


def wav_file(path, seconds=.2, hz=24000, tone=220):
    count = round(seconds * hz)
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, hz, 0, "NONE", "not compressed"))
        out.writeframes(b"".join(struct.pack("<h", round(6000 * math.sin(i * 2*math.pi*tone / hz)))
                                for i in range(count)))
    return path


def ffprobe(path):
    return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_chapters",
                      "-show_streams", "-show_format", "-of", "json", str(path)]))


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)

    def test_wav_export_orders_clips_and_preserves_samples(self):
        a = wav_file(self.p / "一.wav", tone=220)
        b = wav_file(self.p / "二.wav", tone=340)
        dst = audio.export_book([("first", [b, a]), ("second", [a])], self.p / "out.wav", "title")
        def pcm(path):
            with wave.open(str(path)) as f:
                return f.readframes(f.getnframes())
        self.assertEqual(pcm(dst), pcm(b)+pcm(a)+pcm(a))

    def test_bad_input_leaves_previous_export_intact(self):
        src = self.p / "missing.mp3"
        out = self.p / "book.wav"
        out.write_bytes(b"old")
        with self.assertRaises(audio.AudioError):
            audio.export_book([("bad", [src])], out, "book")
        self.assertEqual(out.read_bytes(), b"old")
        self.assertEqual(list(self.p.glob(".assemble-*")), [])
        with self.assertRaises(audio.AudioError):
            audio.export_book([], out, "title")

    def test_does_not_overwrite_input(self):
        a = wav_file(self.p / "a.wav")
        before = a.read_bytes()
        with self.assertRaises(audio.AudioError):
            audio.export_book([("title", [a])], a, "a")
        self.assertEqual(a.read_bytes(), before)

    def test_bad_remote_url_and_accidental_opt_in_rejected(self):
        with patch.dict(os.environ, {"AUDIOBOOK_TTS_BASE_URL":"https://operator.example/v1"}):
            with self.assertRaises(audio.AudioError):
                audio.synthesize("one", "openai:alloy", self.p, {})
            with self.assertRaises(audio.AudioError):
                audio.synthesize("two", "alloy", self.p, {"provider":"openai","base_url":"https://other.example"})
        with patch.dict(os.environ, {"AUDIOBOOK_TTS_BASE_URL":"http://remote.example/v1"}):
            with self.assertRaises(audio.AudioError):
                audio.synthesize("three", "alloy", self.p, {"provider":"openai"})
        self.assertEqual(list(self.p.glob("*.wav")), [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_compatible_api_contract_cache_resume_and_repair(self):
        rendered = wav_file(self.p / "source.wav", hz=16000).read_bytes()
        class Opener:
            def __init__(self): self.calls = []
            def open(self, request, timeout):
                self.calls.append((request.full_url, request.headers, json.loads(request.data)))
                return io.BytesIO(rendered)
        stub = Opener()
        config = {"provider":"openai", "model":"fixture-model"}
        with patch.dict(os.environ, {"AUDIOBOOK_TTS_API_KEY":"local-test-only",
                                     "AUDIOBOOK_TTS_BASE_URL":"https://example.invalid/v1"}), \
             patch("studio.audio.urllib.request.build_opener", return_value=stub):
            a = audio.synthesize("到了。", "openai:A", self.p, config)
            b = audio.synthesize("到了。", "openai:B", self.p, config)
            self.assertNotEqual(a, b)
            stat = a.stat()
            self.assertEqual(a, audio.synthesize("到了。", "openai:A", self.p, config))
            self.assertEqual(a.stat().st_mtime_ns, stat.st_mtime_ns)
            third = audio.synthesize("另一句。", "openai:A", self.p, config)
            self.assertTrue(audio._canonical_frames(third))
            revised = audio.synthesize("到了。", "openai:B", self.p, config | {"voice_revision":"2"})
            self.assertNotEqual(revised, b)
            self.assertEqual(len(stub.calls), 4)
            self.assertEqual(stub.calls[0][0], "https://example.invalid/v1/audio/speech")
            self.assertEqual(stub.calls[0][2]["model"], "fixture-model")
            self.assertEqual(stub.calls[0][2]["voice"], "A")
            self.assertEqual(stub.calls[0][1]["Authorization"], "Bearer local-test-only")
            a.write_bytes(a.read_bytes()[:100])  # Valid header but a truncated PCM payload.
            self.assertEqual(audio.synthesize("到了。", "openai:A", self.p, config), a)
            self.assertEqual(len(stub.calls), 5)
            self.assertEqual(audio._canonical_frames(a), 4800)

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_invalid_remote_audio_is_not_cached(self):
        class Bad:
            def open(self, *args, **kwargs): return io.BytesIO(b"not a wave")
        with patch("studio.audio.urllib.request.build_opener", return_value=Bad()), \
             self.assertRaises(audio.AudioError):
            audio.synthesize("bad reply", "v", self.p, {"provider":"openai"})
        self.assertEqual(list(self.p.iterdir()), [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and ffprobe required")
    def test_real_format_import_m4b_chapters_metadata_and_duration(self):
        first = wav_file(self.p / "first.wav", seconds=.25, hz=48000)
        src = wav_file(self.p / "second.wav", seconds=.5, hz=16000)
        flac = self.p / "second.flac"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(src), str(flac)], check=True)
        title = "Book — 夜"
        ch1, ch2 = "一;#=\\", "二"
        out = audio.export_book([(ch1,[first]),(ch2,[flac])], self.p / "result.m4b", title)
        info = ffprobe(out)
        self.assertEqual([c["tags"]["title"] for c in info["chapters"]], [ch1, ch2])
        self.assertAlmostEqual(float(info["chapters"][1]["start_time"]), .25, places=2)
        self.assertAlmostEqual(float(info["chapters"][1]["end_time"]), .75, places=2)
        self.assertEqual(info["format"]["tags"]["title"], title)
        self.assertEqual(info["streams"][0]["codec_name"], "aac")
        self.assertEqual(info["streams"][0]["channels"], 1)
        self.assertEqual(info["streams"][0]["sample_rate"], str(audio.RATE))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_real_offline_speech_on_installed_engine(self):
        english = [v for v in audio.voices({}) if v["language"].lower().startswith("en")]
        if not english:
            self.skipTest("Install an English voice in eSpeak NG/macOS/FFmpeg Flite")
        clip = audio.synthesize("An open window lets in the morning light.", english[0]["id"], self.p)
        with wave.open(str(clip)) as w:
            self.assertGreater(w.getnframes(), 3000)
            self.assertGreater(len(set(w.readframes(w.getnframes()))), 10)
        self.assertEqual(clip, audio.synthesize("An open window lets in the morning light.", english[0]["id"], self.p))

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_mandarin_installed_or_actionable_diagnostic(self):
        mandarin = [v for v in audio.voices({}) if v["language"].lower().startswith(("zh", "cmn"))]
        if mandarin:
            out = audio.synthesize("黎明之前，灯还亮着。", mandarin[0]["id"], self.p)
            self.assertGreater(audio._canonical_frames(out), 3000)
            variants = [v for v in mandarin if v["id"].endswith("+f3") or v["id"].endswith("+m2")]
            if len(variants) == 2:
                clips = [audio.synthesize("要下雨了。", v["id"], self.p) for v in variants]
                def pcm(path):
                    with wave.open(str(path)) as w:
                        return w.readframes(w.getnframes())
                self.assertNotEqual(pcm(clips[0]), pcm(clips[1]))
        elif any(v["provider"] == "flite" for v in audio.voices({})):
            with self.assertRaisesRegex(audio.AudioError, "Mandarin"):
                audio.synthesize("汉字", "default", self.p, {"provider":"flite"})
        else:
            self.skipTest("No testable offline speech engine")

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg required")
    def test_limits_refuse_instead_of_truncating(self):
        src = wav_file(self.p / "raw.wav", seconds=1.1, hz=16000)
        with patch.object(audio, "MAX_CLIP_SECONDS", 1), self.assertRaises(audio.AudioError):
            audio.export_book([("a",[src])], self.p / "book.wav", "x")
        self.assertFalse((self.p/"book.wav").exists())


if __name__ == "__main__":
    unittest.main()
