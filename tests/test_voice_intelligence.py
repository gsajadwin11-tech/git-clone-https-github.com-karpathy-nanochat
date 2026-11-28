import sqlite3
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from sara.core.voice_intelligence import (
    SpeakerProfileStore, VoiceAttributeAnalyzer, VoiceIntelligence,
    VoiceIntelligenceError,
)


class FakeEmbedder:
    def embed(self, samples, sample_rate):
        # Deterministic test double only; not a real speaker-recognition model.
        marker = float(np.mean(np.asarray(samples)))
        return np.array([1.0, 0.0] if marker >= 0 else [0.0, 1.0], dtype=np.float32)


def write_wav(path: Path, samples: np.ndarray, rate=16000):
    pcm = np.clip(samples * 32767, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(rate)
        wav.writeframes(pcm.tobytes())


class VoiceIntelligenceTests(unittest.TestCase):
    def test_profile_store_closes_every_sqlite_connection(self):
        with tempfile.TemporaryDirectory() as d:
            store = SpeakerProfileStore(Path(d) / "voice.sqlite")
            original_connect = sqlite3.connect
            opened = []

            class TrackingConnection(sqlite3.Connection):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, **kwargs)
                    self.closed_by_test = False

                def close(self):
                    self.closed_by_test = True
                    super().close()

            def tracked_connect():
                connection = original_connect(store.db_path, factory=TrackingConnection)
                opened.append(connection)
                return connection

            store._connect = tracked_connect
            profile = store.enroll("گویندهٔ آزمایشی", [1, 0], consent=True)
            self.assertEqual(len(store.list_profiles()), 1)
            self.assertIsNotNone(store.match([1, 0]))
            self.assertTrue(store.delete(profile.speaker_id))
            self.assertTrue(opened)
            self.assertTrue(all(connection.closed_by_test for connection in opened))

    def test_profile_requires_explicit_consent(self):
        with tempfile.TemporaryDirectory() as d:
            store = SpeakerProfileStore(Path(d) / "voice.sqlite")
            with self.assertRaises(PermissionError):
                store.enroll("آزمایشی", [1, 0], consent=False)

    def test_profile_enroll_match_and_delete(self):
        with tempfile.TemporaryDirectory() as d:
            store = SpeakerProfileStore(Path(d) / "voice.sqlite")
            profile = store.enroll("گویندهٔ آزمایشی", [3, 0], consent=True)
            match = store.match([1, 0], threshold=0.7)
            self.assertEqual(match[0], profile.speaker_id)
            self.assertEqual(match[1], "گویندهٔ آزمایشی")
            self.assertTrue(store.delete(profile.speaker_id))
            self.assertIsNone(store.match([1, 0], threshold=0.7))

    def test_pitch_analyzer_returns_unknown_for_silence(self):
        result = VoiceAttributeAnalyzer().analyze(np.zeros(16000, dtype=np.float32))
        self.assertEqual(result.label, "unknown")
        self.assertIsNone(result.median_f0_hz)

    def test_pitch_analyzer_detects_clear_low_and_high_pitch_bands(self):
        rate = 16000
        t = np.arange(rate * 2, dtype=np.float32) / rate
        analyzer = VoiceAttributeAnalyzer()
        low = analyzer.analyze((0.3 * np.sin(2 * np.pi * 100 * t)).astype(np.float32), rate)
        high = analyzer.analyze((0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), rate)
        self.assertEqual(low.label, "masculine_sounding")
        self.assertEqual(high.label, "feminine_sounding")
        self.assertGreater(low.confidence, 0.5)
        self.assertGreater(high.confidence, 0.5)

    def test_analysis_without_embedder_does_not_claim_identity(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "silence.wav"
            write_wav(path, np.zeros(16000, dtype=np.float32))
            intelligence = VoiceIntelligence(SpeakerProfileStore(Path(d) / "db.sqlite"))
            result = intelligence.analyze_wav(path)
            self.assertEqual(result["speaker"]["speaker_id"], "speaker_unknown")
            self.assertFalse(result["speaker"]["recognition_available"])
            self.assertEqual(result["voice_attribute"].label, "unknown")

    def test_enrollment_fails_closed_without_local_embedding_model(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "voice.wav"
            write_wav(path, np.zeros(16000, dtype=np.float32))
            intelligence = VoiceIntelligence(SpeakerProfileStore(Path(d) / "db.sqlite"))
            with self.assertRaises(VoiceIntelligenceError):
                intelligence.enroll_wav(path, "نام", consent=True)

    def test_local_embedding_match_works_with_test_double(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "voice.wav"
            write_wav(path, np.ones(32000, dtype=np.float32) * 0.1)
            store = SpeakerProfileStore(Path(d) / "db.sqlite")
            store.enroll("گوینده", [1, 0], consent=True)
            result = VoiceIntelligence(store, FakeEmbedder()).analyze_wav(path)
            self.assertEqual(result["speaker"]["registered_name"], "گوینده")
            self.assertTrue(result["speaker"]["recognition_available"])

    def test_diarization_requires_embedding_backend(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "voice.wav"
            write_wav(path, np.ones(32000, dtype=np.float32) * 0.1)
            intelligence = VoiceIntelligence(SpeakerProfileStore(Path(d) / "db.sqlite"))
            with self.assertRaises(VoiceIntelligenceError):
                intelligence.diarize_wav(path)


if __name__ == "__main__":
    unittest.main()
