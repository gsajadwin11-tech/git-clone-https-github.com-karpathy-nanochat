"""Privacy-first local speaker analysis for SARA.

This module separates three different tasks:
* acoustic voice-attribute estimation (never a statement about gender identity),
* speaker diarization (anonymous speaker labels), and
* optional recognition of explicitly enrolled speakers (consent required).

No network access is performed. Embeddings are sensitive biometric-like data;
only embeddings, not source recordings, are persisted by the enrollment API.
"""
from __future__ import annotations

import json
import math
import sqlite3
import wave
from dataclasses import dataclass
from contextlib import closing
from pathlib import Path
from typing import Protocol, Sequence

import numpy as np


class VoiceIntelligenceError(RuntimeError):
    pass


@dataclass(frozen=True)
class VoiceAttribute:
    label: str  # masculine_sounding | feminine_sounding | unknown
    median_f0_hz: float | None
    confidence: float
    note: str = "ویژگی صوتی است و جنسیت یا هویت فرد را تعیین نمی‌کند."


@dataclass(frozen=True)
class SpeakerSegment:
    start_seconds: float
    end_seconds: float
    speaker_id: str
    registered_name: str | None = None
    voice_attribute: VoiceAttribute | None = None


@dataclass(frozen=True)
class SpeakerProfile:
    speaker_id: str
    display_name: str
    created_at: str


class EmbeddingProvider(Protocol):
    def embed(self, samples: np.ndarray, sample_rate: int) -> np.ndarray: ...


class SpeechBrainLocalEmbeddingProvider:
    """Optional ECAPA-TDNN adapter; model_dir must be a pre-downloaded local folder."""
    def __init__(self, model_dir: str | Path, device: str = "cpu"):
        self.model_dir = Path(model_dir).expanduser()
        if not self.model_dir.is_dir():
            raise VoiceIntelligenceError("پوشهٔ مدل محلی SpeechBrain پیدا نشد؛ دانلود خودکار انجام نمی‌شود.")
        self.device = device
        self._encoder = None

    def _load(self):
        if self._encoder is None:
            try:
                from speechbrain.inference.speaker import EncoderClassifier
            except ImportError as exc:
                raise VoiceIntelligenceError("برای شناخت گوینده، بستهٔ speechbrain نصب نیست.") from exc
            self._encoder = EncoderClassifier.from_hparams(
                source=str(self.model_dir), savedir=str(self.model_dir),
                run_opts={"device": self.device},
            )
        return self._encoder

    def embed(self, samples: np.ndarray, sample_rate: int) -> np.ndarray:
        if sample_rate != 16000:
            raise VoiceIntelligenceError("مدل محلی گوینده در این نسخه ورودی ۱۶۰۰۰ هرتز می‌خواهد.")
        import torch
        audio = torch.from_numpy(np.asarray(samples, dtype=np.float32)).unsqueeze(0)
        with torch.no_grad():
            vector = self._load().encode_batch(audio).squeeze().detach().cpu().numpy()
        vector = np.asarray(vector, dtype=np.float32).reshape(-1)
        norm = float(np.linalg.norm(vector))
        if not norm or not np.isfinite(norm):
            raise VoiceIntelligenceError("بردار ویژگی صوتی معتبر تولید نشد.")
        return vector / norm


class SpeakerProfileStore:
    """SQLite store for consented speaker embeddings; never stores raw audio."""
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS speaker_profiles (
                speaker_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
                embedding_json TEXT NOT NULL, consent INTEGER NOT NULL CHECK(consent=1),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def enroll(self, display_name: str, embedding: Sequence[float], *, consent: bool) -> SpeakerProfile:
        if consent is not True:
            raise PermissionError("ثبت صدای افراد فقط با رضایت صریح خودشان مجاز است.")
        name = display_name.strip()
        vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
        if not name or vector.size == 0 or not np.all(np.isfinite(vector)):
            raise ValueError("نام و بردار صوتی معتبر لازم است.")
        vector = vector / max(float(np.linalg.norm(vector)), 1e-12)
        import uuid
        speaker_id = "spk_" + uuid.uuid4().hex[:12]
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO speaker_profiles(speaker_id,display_name,embedding_json,consent) VALUES(?,?,?,1)",
                       (speaker_id, name, json.dumps(vector.tolist())))
            row = db.execute("SELECT created_at FROM speaker_profiles WHERE speaker_id=?", (speaker_id,)).fetchone()
        return SpeakerProfile(speaker_id, name, row[0])

    def list_profiles(self) -> list[SpeakerProfile]:
        with closing(self._connect()) as db, db:
            rows = db.execute("SELECT speaker_id,display_name,created_at FROM speaker_profiles ORDER BY created_at").fetchall()
        return [SpeakerProfile(*row) for row in rows]

    def delete(self, speaker_id: str) -> bool:
        with closing(self._connect()) as db, db:
            cur = db.execute("DELETE FROM speaker_profiles WHERE speaker_id=?", (speaker_id,))
            return cur.rowcount > 0

    def match(self, embedding: Sequence[float], threshold: float = 0.78) -> tuple[str, str, float] | None:
        query = np.asarray(embedding, dtype=np.float32).reshape(-1)
        qnorm = float(np.linalg.norm(query))
        if not qnorm:
            return None
        query = query / qnorm
        with closing(self._connect()) as db, db:
            rows = db.execute("SELECT speaker_id,display_name,embedding_json FROM speaker_profiles WHERE consent=1").fetchall()
        best = None
        for speaker_id, name, raw in rows:
            candidate = np.asarray(json.loads(raw), dtype=np.float32)
            if candidate.shape != query.shape:
                continue
            score = float(np.dot(query, candidate))
            if best is None or score > best[2]:
                best = (speaker_id, name, score)
        return best if best and best[2] >= threshold else None


class VoiceAttributeAnalyzer:
    """Conservative pitch-based estimate; deliberately returns unknown often."""
    def __init__(self, min_voiced_frames: int = 5):
        self.min_voiced_frames = min_voiced_frames

    @staticmethod
    def _estimate_f0(frame: np.ndarray, sample_rate: int) -> float | None:
        frame = np.asarray(frame, dtype=np.float64)
        if frame.size < 256:
            return None
        frame = frame - np.mean(frame)
        frame *= np.hanning(frame.size)
        energy = float(np.dot(frame, frame))
        if energy < 1e-7:
            return None
        corr = np.correlate(frame, frame, mode="full")[frame.size - 1:]
        min_lag = max(1, int(sample_rate / 350))
        max_lag = min(len(corr) - 1, int(sample_rate / 65))
        if max_lag <= min_lag:
            return None
        lag = min_lag + int(np.argmax(corr[min_lag:max_lag + 1]))
        if corr[lag] / max(corr[0], 1e-12) < 0.25:
            return None
        f0 = sample_rate / lag
        return f0 if 65 <= f0 <= 350 else None

    def analyze(self, samples: np.ndarray, sample_rate: int = 16000) -> VoiceAttribute:
        audio = np.asarray(samples, dtype=np.float32).reshape(-1)
        frame_len = int(sample_rate * 0.04)
        values = []
        for start in range(0, max(0, len(audio) - frame_len), frame_len):
            f0 = self._estimate_f0(audio[start:start + frame_len], sample_rate)
            if f0 is not None:
                values.append(f0)
        if len(values) < self.min_voiced_frames:
            return VoiceAttribute("unknown", None, 0.0)
        median = float(np.median(values))
        spread = float(np.percentile(values, 75) - np.percentile(values, 25))
        # These wide guard bands are intentionally conservative; pitch overlaps
        # substantially across people and is not a reliable gender classifier.
        if median < 125:
            label, confidence = "masculine_sounding", min(0.85, 0.55 + (125 - median) / 180)
        elif median > 210:
            label, confidence = "feminine_sounding", min(0.85, 0.55 + (median - 210) / 180)
        else:
            label, confidence = "unknown", 0.25
        if spread > 90:
            label, confidence = "unknown", min(confidence, 0.2)
        return VoiceAttribute(label, median, round(confidence, 2))


class VoiceIntelligence:
    """Offline analysis facade. Recognition is disabled until a local embedder is configured."""
    def __init__(self, profiles: SpeakerProfileStore, embedder: EmbeddingProvider | None = None,
                 attribute_analyzer: VoiceAttributeAnalyzer | None = None,
                 match_threshold: float = 0.78):
        self.profiles = profiles
        self.embedder = embedder
        self.attribute_analyzer = attribute_analyzer or VoiceAttributeAnalyzer()
        self.match_threshold = match_threshold

    @staticmethod
    def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
        with wave.open(str(path), "rb") as wav:
            channels, width, rate, count = wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()
            raw = wav.readframes(count)
        if width == 1:
            data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128
        elif width == 2:
            data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        elif width == 4:
            data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648
        else:
            raise VoiceIntelligenceError(f"فرمت PCM با عمق {width * 8} بیت پشتیبانی نمی‌شود.")
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1)
        return data, rate

    def enroll_wav(self, path: str | Path, display_name: str, *, consent: bool) -> SpeakerProfile:
        if not consent:
            raise PermissionError("برای ثبت پروفایل صوتی باید رضایت صریح گوینده ثبت شود.")
        if self.embedder is None:
            raise VoiceIntelligenceError("مدل محلی استخراج ویژگی گوینده تنظیم نشده است؛ ثبت صدا هنوز فعال نیست.")
        samples, rate = self.read_wav(path)
        vector = self.embedder.embed(samples, rate)
        return self.profiles.enroll(display_name, vector, consent=True)

    def analyze_wav(self, path: str | Path) -> dict[str, object]:
        samples, rate = self.read_wav(path)
        attribute = self.attribute_analyzer.analyze(samples, rate)
        if self.embedder is None:
            speaker = {"speaker_id": "speaker_unknown", "registered_name": None, "recognition_available": False}
        else:
            vector = self.embedder.embed(samples, rate)
            match = self.profiles.match(vector, self.match_threshold)
            speaker = ({"speaker_id": match[0], "registered_name": match[1], "similarity": round(match[2], 3),
                        "recognition_available": True} if match else
                       {"speaker_id": "speaker_unregistered", "registered_name": None, "recognition_available": True})
        return {"speaker": speaker, "voice_attribute": attribute, "sample_rate": rate,
                "privacy_note": "فایل صوتی ذخیره یا ارسال نشد؛ ویژگی صوتی صرفاً تخمینی است."}

    def diarize_wav(self, path: str | Path, *, window_seconds: float = 2.0,
                    hop_seconds: float = 1.0) -> list[SpeakerSegment]:
        """Coarse windowed diarization. Requires a local embedding model.

        For overlapping speech or rapid turn-taking, use a dedicated local
        diarization model in a future adapter; this method does not claim that
        coarse windows are word-accurate.
        """
        if self.embedder is None:
            raise VoiceIntelligenceError("تفکیک گویندگان به مدل embedding محلی نیاز دارد.")
        samples, rate = self.read_wav(path)
        if rate != 16000:
            raise VoiceIntelligenceError("برای تفکیک گویندگان، فایل WAV باید ۱۶۰۰۰ هرتز باشد.")
        win = max(1, int(window_seconds * rate)); hop = max(1, int(hop_seconds * rate))
        segments: list[SpeakerSegment] = []
        anonymous: list[np.ndarray] = []
        anonymous_ids: list[str] = []
        for start in range(0, max(1, len(samples) - win + 1), hop):
            chunk = samples[start:start + win]
            if len(chunk) < win or float(np.sqrt(np.mean(chunk ** 2))) < 0.008:
                continue
            vector = self.embedder.embed(chunk, rate)
            match = self.profiles.match(vector, self.match_threshold)
            if match:
                speaker_id, name = match[0], match[1]
            else:
                scores = [float(np.dot(vector, known)) if known.shape == vector.shape else -1 for known in anonymous]
                best_idx = int(np.argmax(scores)) if scores else -1
                if best_idx >= 0 and scores[best_idx] >= self.match_threshold:
                    speaker_id, name = anonymous_ids[best_idx], None
                    anonymous[best_idx] = (anonymous[best_idx] + vector) / np.linalg.norm(anonymous[best_idx] + vector)
                else:
                    speaker_id, name = f"speaker_{len(anonymous) + 1}", None
                    anonymous.append(vector); anonymous_ids.append(speaker_id)
            attr = self.attribute_analyzer.analyze(chunk, rate)
            segment = SpeakerSegment(start / rate, min((start + win) / rate, len(samples) / rate),
                                     speaker_id, name, attr)
            if segments and segments[-1].speaker_id == segment.speaker_id and segment.start_seconds <= segments[-1].end_seconds:
                previous = segments[-1]
                segments[-1] = SpeakerSegment(previous.start_seconds, segment.end_seconds,
                                              previous.speaker_id, previous.registered_name,
                                              previous.voice_attribute)
            else:
                segments.append(segment)
        return segments
