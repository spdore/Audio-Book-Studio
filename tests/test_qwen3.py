from __future__ import annotations

import os
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from studio import audio, qwen3


class Qwen3Tests(unittest.TestCase):
    def test_telemetry_optout_precedes_optional_runtime_imports(self):
        def import_guard(name, *args, **kwargs):
            if name == "numpy":
                self.assertEqual(os.environ["ORT_DISABLE_TELEMETRY"], "1")
                self.assertEqual(os.environ["HF_HUB_DISABLE_TELEMETRY"], "1")
                raise ImportError("optional runtime deliberately not loaded")
            raise AssertionError(f"Unexpected import before telemetry check: {name}")
        with patch.dict(os.environ, {"ORT_DISABLE_TELEMETRY":"0", "HF_HUB_DISABLE_TELEMETRY":"0"}):
            with patch("builtins.__import__", side_effect=import_guard):
                with self.assertRaises(qwen3.QwenError):
                    qwen3._load("/unused")

    def test_sentence_partition_preserves_content_and_caps_length(self):
        source = "天亮以前，许梨从重庆寄来一封信。\n你听！“雨来了。”\n" + "没有标点" * 90
        pieces = qwen3.chunks(source)
        self.assertEqual("".join(pieces), source.replace("\n", ""))
        self.assertTrue(all(0 < len(p) <= 115 for p in pieces))
        self.assertIn("你听！", pieces)

    def test_explicit_missing_model_or_runtime_is_not_remote_fallback(self):
        for env in ("", "/nonexistent-qwen-assets"):
            with patch.dict(os.environ, {"AUDIOBOOK_QWEN3_MODEL_DIR": env}), patch.object(audio, "_remote_wav") as remote:
                with self.assertRaisesRegex(audio.AudioError, "模型|Qwen3"):
                    audio._resolve_voice("", {"provider":"qwen3"}, "现在下雨了。")
                remote.assert_not_called()
        with patch.object(qwen3, "fingerprint", return_value=("fixture",)), patch.object(qwen3, "ready", return_value=False):
            with self.assertRaisesRegex(audio.AudioError, "运行库"):
                audio._resolve_voice("", {"provider":"qwen3"}, "现在下雨了。")

    @patch.object(qwen3, "ready", return_value=True)
    @patch.object(qwen3, "fingerprint", return_value=("fixture",))
    def test_voice_offer_and_default_after_configuring_offline_weights(self, _fingerprint, _ready):
        self.assertEqual([x["id"] for x in audio.voices({"provider":"qwen3"})],
                         ["qwen3:serena", "qwen3:vivian", "qwen3:dylan"])
        with patch.dict(os.environ, {"AUDIOBOOK_QWEN3_MODEL_DIR": "/local-fixture"}):
            self.assertEqual(audio._resolve_voice("", {"provider":"auto"}, "现在下雨了。"), ("qwen3", "serena"))
            self.assertEqual(audio._resolve_voice("qwen3:dylan", {"provider":"auto"}, "今天天气真好。"), ("qwen3", "dylan"))
            with self.assertRaisesRegex(audio.AudioError, "声线"):
                audio._resolve_voice("qwen3:arbitrary", {"provider":"auto"}, "现在下雨了。")

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg not installed")
    def test_wave_cache_is_offline_and_includes_asset_revision(self):
        def render(text, voice, output, key):
            with wave.open(str(output), "wb") as w:
                w.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                w.writeframes(b"\x90\x03\x70\xfc" * 6000)
        with tempfile.TemporaryDirectory() as d, patch.object(qwen3, "ready", return_value=True), \
             patch.object(qwen3, "fingerprint", return_value=("fixture", 1)) as assets, \
             patch.object(qwen3, "synthesize", side_effect=render) as synth, patch.object(audio, "_remote_wav") as remote:
            directory = Path(d)
            cfg = {"provider":"qwen3"}
            a = audio.synthesize("听见雨声。", "qwen3:serena", directory, cfg)
            self.assertEqual(a, audio.synthesize("听见雨声。", "qwen3:serena", directory, cfg))
            assets.return_value = ("fixture", 2)
            self.assertNotEqual(a, audio.synthesize("听见雨声。", "qwen3:serena", directory, cfg))
            self.assertEqual(synth.call_count, 2)
            remote.assert_not_called()
