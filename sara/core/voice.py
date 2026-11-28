"""Local-first voice subsystem for SARA.

Optional runtime dependencies are imported lazily so the core engine remains
usable without audio packages. No network calls are made by this module.
"""
from __future__ import annotations

import os
import queue
import time
import wave
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


@dataclass(frozen=True)
class VoiceConfig:
    """Paths for a local Piper voice and optional local Whisper model."""
    piper_executable: str = "piper"
    piper_model: Optional[Path] = None
    whisper_model: str = ""
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    language: str = "fa"
    sample_rate: int = 16000
    chunk_seconds: float = 0.8
    silence_seconds: float = 0.9
    speech_threshold: float = 0.012
    max_utterance_seconds: float = 12.0

    @classmethod
    def from_environment(cls) -> "VoiceConfig":
        model = os.environ.get("SARA_PIPER_MODEL")
        return cls(
            piper_executable=os.environ.get("SARA_PIPER_BIN", "piper"),
            piper_model=Path(model).expanduser() if model else None,
            whisper_model=os.environ.get("SARA_WHISPER_MODEL", ""),
            whisper_device=os.environ.get("SARA_WHISPER_DEVICE", "cpu"),
            whisper_compute_type=os.environ.get("SARA_WHISPER_COMPUTE", "int8"),
            sample_rate=int(os.environ.get("SARA_MIC_SAMPLE_RATE", "16000")),
        )


class VoiceUnavailable(RuntimeError):
    pass


class LocalVoiceEngine:
    """Offline TTS/STT adapter. Models must be installed locally by the user."""
    def __init__(self, config: VoiceConfig | None = None):
        self.config = config or VoiceConfig.from_environment()
        self._whisper = None
        self._whisper_lock = threading.Lock()

    def status(self) -> dict[str, object]:
        piper = shutil.which(self.config.piper_executable) or Path(self.config.piper_executable).exists()
        model_ok = bool(self.config.piper_model and self.config.piper_model.is_file())
        return {
            "tts_ready": bool(piper and model_ok),
            "piper_found": bool(piper),
            "voice_model_found": model_ok,
            "voice_model": str(self.config.piper_model) if self.config.piper_model else None,
            "stt_ready": self._module_available("faster_whisper"),
        }

    @staticmethod
    def _module_available(name: str) -> bool:
        try:
            __import__(name)
            return True
        except ImportError:
            return False

    def speak(self, text: str, *, play: bool = True) -> Path:
        text = text.strip()
        if not text:
            raise ValueError("متنی برای خواندن وجود ندارد.")
        exe = shutil.which(self.config.piper_executable)
        if not exe and Path(self.config.piper_executable).is_file():
            exe = str(Path(self.config.piper_executable))
        if not exe:
            raise VoiceUnavailable("Piper نصب نیست؛ مسیر اجرایی را در SARA_PIPER_BIN تنظیم کنید.")
        if not self.config.piper_model or not self.config.piper_model.is_file():
            raise VoiceUnavailable("مدل صدای فارسی Piper تنظیم یا نصب نشده است؛ SARA_PIPER_MODEL را تنظیم کنید.")
        fd, name = tempfile.mkstemp(prefix="sara_voice_", suffix=".wav")
        os.close(fd)
        output = Path(name)
        try:
            result = subprocess.run(
                [exe, "--model", str(self.config.piper_model), "--output_file", str(output)],
                input=text, text=True, capture_output=True, timeout=120, check=False,
            )
            if result.returncode != 0 or not output.exists() or output.stat().st_size == 0:
                detail = (result.stderr or result.stdout or "خطای نامشخص Piper").strip()
                raise VoiceUnavailable(f"تولید صدا ناموفق بود: {detail[-1200:]}")
            if play:
                try:
                    import soundfile as sf
                    import sounddevice as sd
                    audio, rate = sf.read(str(output), dtype="float32")
                    sd.play(audio, rate)
                    sd.wait()
                except ImportError as exc:
                    raise VoiceUnavailable("برای پخش صدا، sounddevice و soundfile را نصب کنید.") from exc
            return output
        except Exception:
            output.unlink(missing_ok=True)
            raise

    def stop_playback(self) -> None:
        """Stop current local audio playback (useful for user interruption)."""
        try:
            import sounddevice as sd
            sd.stop()
        except ImportError as exc:
            raise VoiceUnavailable("برای کنترل پخش، sounddevice نصب نشده است.") from exc

    def transcribe(self, audio_file: str | Path) -> str:
        path = Path(audio_file)
        if not path.is_file():
            raise FileNotFoundError(path)
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise VoiceUnavailable("برای تشخیص گفتار، بسته faster-whisper نصب نشده است.") from exc
        model_path = Path(self.config.whisper_model).expanduser()
        if not model_path.is_dir():
            raise VoiceUnavailable(
                "برای اجرای کاملاً آفلاین، مسیر پوشه مدل Whisper را در SARA_WHISPER_MODEL تنظیم کنید؛ "
                "نام مدل به‌تنهایی ممکن است باعث تلاش برای دانلود شود."
            )
        with self._whisper_lock:
            if self._whisper is None:
                self._whisper = WhisperModel(
                    str(model_path), device=self.config.whisper_device,
                    compute_type=self.config.whisper_compute_type,
                )
            model = self._whisper
        segments, _info = model.transcribe(str(path), language=self.config.language, vad_filter=True)
        return " ".join(segment.text.strip() for segment in segments).strip()


class VoiceTask:
    """Run a voice operation on a daemon thread without blocking the GUI."""
    def __init__(self, operation: Callable[[], object], on_success: Callable[[object], None],
                 on_error: Callable[[Exception], None]):
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(operation, on_success, on_error), daemon=True)
        self._operation = operation
        self._on_success = on_success
        self._on_error = on_error

    def start(self) -> "VoiceTask":
        self._thread.start()
        return self

    def _run(self, operation, on_success, on_error):
        if self._cancel.is_set():
            return
        try:
            result = operation()
            if not self._cancel.is_set():
                on_success(result)
        except Exception as exc:
            if not self._cancel.is_set():
                on_error(exc)

    def cancel(self) -> None:
        # Cancels delivery of callbacks; an active Piper/audio operation may finish.
        self._cancel.set()

    @property
    def is_alive(self) -> bool:
        return self._thread.is_alive()


class LiveVoiceSession:
    """Continuous local microphone capture with silence-based utterance detection.

    The audio callback only enqueues frames; transcription runs on a worker
    thread. No cloud service or network access is used.
    """
    def __init__(self, engine: LocalVoiceEngine, on_transcript: Callable[[str], None],
                 on_error: Callable[[Exception], None], *, device=None):
        self.engine = engine
        self.on_transcript = on_transcript
        self.on_error = on_error
        self.device = device
        self._stop = threading.Event()
        self._frames: queue.Queue = queue.Queue(maxsize=80)
        self._thread: threading.Thread | None = None
        self._stream = None

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> "LiveVoiceSession":
        if self.is_running:
            return self
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise VoiceUnavailable("برای میکروفون زنده، sounddevice را نصب کنید.") from exc
        self._stop.clear()
        while True:
            try: self._frames.get_nowait()
            except queue.Empty: break
        def callback(indata, frames, time_info, status):
            if self._stop.is_set():
                return
            try:
                self._frames.put_nowait(indata.copy())
            except queue.Full:
                # Drop oldest audio rather than blocking PortAudio's callback.
                try: self._frames.get_nowait()
                except queue.Empty: pass
                try: self._frames.put_nowait(indata.copy())
                except queue.Full: pass
        self._stream = sd.InputStream(samplerate=self.engine.config.sample_rate,
            channels=1, dtype="float32", callback=callback, device=self.device,
            blocksize=max(1, int(self.engine.config.sample_rate * self.engine.config.chunk_seconds)))
        self._stream.start()
        self._thread = threading.Thread(target=self._consume, name="sara-live-stt", daemon=True)
        self._thread.start()
        return self

    def _consume(self) -> None:
        import numpy as np
        import soundfile as sf
        frames = []
        active = False
        silence = 0.0
        duration = 0.0
        cfg = self.engine.config
        chunk_s = cfg.chunk_seconds
        try:
            while not self._stop.is_set():
                try: chunk = self._frames.get(timeout=0.15)
                except queue.Empty: continue
                chunk = np.asarray(chunk, dtype="float32").reshape(-1)
                rms = float(np.sqrt(np.mean(np.square(chunk)))) if chunk.size else 0.0
                frames.append(chunk)
                duration += chunk.size / cfg.sample_rate
                if rms >= cfg.speech_threshold:
                    active = True
                    silence = 0.0
                elif active:
                    silence += chunk_s
                if active and (silence >= cfg.silence_seconds or duration >= cfg.max_utterance_seconds):
                    audio = np.concatenate(frames) if frames else np.array([], dtype="float32")
                    if audio.size:
                        import tempfile
                        fd, name = tempfile.mkstemp(prefix="sara_live_", suffix=".wav")
                        os.close(fd)
                        try:
                            sf.write(name, audio, cfg.sample_rate)
                            transcript = self.engine.transcribe(name)
                            if transcript.strip() and not self._stop.is_set():
                                self.on_transcript(transcript.strip())
                        finally:
                            Path(name).unlink(missing_ok=True)
                    frames, active, silence, duration = [], False, 0.0, 0.0
                elif not active and duration > 1.5:
                    # Keep a short pre-roll window so initial syllables are not lost.
                    frames = frames[-2:]
                    duration = sum(x.size for x in frames) / cfg.sample_rate
        except Exception as exc:
            if not self._stop.is_set():
                self.on_error(exc)

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._stream is not None:
            try: self._stream.stop(); self._stream.close()
            finally: self._stream = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
