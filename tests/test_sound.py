"""Content-level verification for the production desk, no external API."""
import base64
import json
import math
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

from studio import sound
from studio.server import Studio

class ProductionDesk(unittest.TestCase):
    def test_reject_importable_processor_expressions(self):
        for s in [{"speed":"1;bad"},{"lead":-1},{"tail":float("nan")},{"pitch":9},{"denoise":False}]:
            with self.assertRaises(ValueError): sound.segment(s)
        with self.assertRaises(ValueError): sound.tracks({"music":{"clip":"../audio.wav"}})
        with self.assertRaises(ValueError): sound.tracks({"narration":{"muted":1}})
        self.assertEqual(sound.gain({"dialogue":{"solo":True}}, "narration"),-120)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Requires local audio tools")
    def test_timing_mixer_and_audio_codecs(self):
        from studio import audio
        if not any(v['id']=='flite:slt' for v in audio.voices()): self.skipTest("Flite unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); st=Studio(d); self.addCleanup(st.pool.shutdown)
            f=d/'bed.wav'
            with wave.open(str(f),'wb') as w:
                w.setparams((1,2,24000,0,'NONE','not compressed'))
                w.writeframes(b''.join(struct.pack('<h',int(8000*math.sin(2*math.pi*330*i/24000))) for i in range(2400)))
            bed=st.upload({"filename":"ambience.wav","data":base64.b64encode(f.read_bytes()).decode()})
            self.assertAlmostEqual(audio.asset_peaks(st.upload_path(bed))['duration'],.1)
            base=audio.synthesize("The rain stopped.",'flite:slt',d/'cache')
            settings={"lead":.12,"tail":.18}
            fx=audio.synthesize("The rain stopped.",'flite:slt',d/'cache',settings)
            self.assertAlmostEqual(audio.peaks(fx)["duration"]-audio.peaks(base)["duration"],.30,places=3)
            self.assertNotEqual(audio.peaks(fx)['peaks'],audio.peaks(base)['peaks'])
            pitch=audio.synthesize("The rain stopped.",'flite:slt',d/'cache',{"pitch":2,"denoise":.5,"speed":.9})
            self.assertGreater(audio.peaks(pitch)['duration'],0)
            args={"title":"Weather","text":"The rain stopped.","cast":{"narrator":"flite:slt"},"chapters":[{"title":"Rain","segments":[{"speaker":"narrator","text":"The rain stopped.","sound":settings}]}], "sound":{"narration":{"muted":True},"ambience":{"clip":bed,"gain":-8,"name":"ambient.wav"}}}
            saved=st.save_project(args)
            self.assertEqual(saved['chapters'][0]['segments'][0]['sound'],settings)
            self.assertEqual(st.project(saved['id'])['sound'],args['sound'])
            def render(fmt):
                k=st.render({"project_id":saved['id'],"format":fmt})['id']
                for _ in range(300):
                    if st.job(k)['status'] not in ('running','queued'): break
                    time.sleep(.025)
                self.assertEqual(st.job(k)['status'],'complete',st.job(k))
                return d/'exports'/f'{k}.{fmt}'
            mix=render('wav')
            with wave.open(str(mix),'rb') as w:
                vals=struct.unpack('<'+'h'*2400,w.readframes(2400))
                self.assertGreater(max(vals),2000)
                self.assertLess(max(vals),4000)
            args={**saved,"sound":{"narration":{"muted":True},"ambience":{"clip":bed,"muted":True}}}
            st.save_project(args);quiet=render('wav')
            with wave.open(str(quiet),'rb') as w: self.assertFalse(any(w.readframes(w.getnframes())))
            mp3=render('mp3')
            probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(mp3)]))['streams'][0]
            self.assertEqual(probe["codec_name"],"mp3")
            self.assertEqual(int(probe["bit_rate"]),320000)
