import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sara.core.voice import LocalVoiceEngine, VoiceConfig, VoiceTask, VoiceUnavailable, LiveVoiceSession


class VoiceTests(unittest.TestCase):
    def test_status_without_model_is_not_ready(self):
        engine = LocalVoiceEngine(VoiceConfig(piper_executable="missing-piper", piper_model=None))
        status = engine.status()
        self.assertFalse(status["tts_ready"])
        self.assertFalse(status["voice_model_found"])

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            LocalVoiceEngine().speak("  ")

    def test_missing_piper_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            model = Path(d) / "voice.onnx"
            model.write_bytes(b"fake")
            engine = LocalVoiceEngine(VoiceConfig(piper_executable="no-such-piper", piper_model=model))
            with patch("sara.core.voice.shutil.which", return_value=None):
                with self.assertRaises(VoiceUnavailable):
                    engine.speak("سلام")

    def test_live_voice_reports_missing_microphone_dependency(self):
        import builtins
        original_import = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name == "sounddevice":
                raise ImportError("mock missing")
            return original_import(name, *args, **kwargs)
        session = LiveVoiceSession(LocalVoiceEngine(), lambda text: None, lambda exc: None)
        with patch("builtins.__import__", side_effect=guarded):
            with self.assertRaises(VoiceUnavailable):
                session.start()

    def test_voice_task_runs_off_caller_thread(self):
        import threading
        done = threading.Event()
        result = []
        caller = threading.get_ident()
        VoiceTask(lambda: 42, lambda x: (result.append((x, threading.get_ident())), done.set()),
                  lambda e: done.set()).start()
        self.assertTrue(done.wait(2))
        self.assertEqual(result[0][0], 42)
        self.assertNotEqual(result[0][1], caller)


if __name__ == "__main__":
    unittest.main()
