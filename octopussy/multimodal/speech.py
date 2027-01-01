"""
Speech-to-Text (STT) and Text-to-Speech (TTS) with real, locally installed engines.

TTS: ``espeak-ng``, ``espeak`` or ``pico2wave`` (first one found, or the one named).
STT: the command in ``OCTO_STT_COMMAND`` (placeholder ``{input}``, prints the transcript),
     otherwise the Python package ``faster_whisper`` or ``whisper`` if installed
     (model from ``OCTO_STT_MODEL``, default ``base``).

When no engine is available, ``SpeechUnavailableError`` is raised. There is no stand-in output.
"""

import os
import shlex
import shutil
import subprocess
from typing import List, Optional


class SpeechUnavailableError(RuntimeError):
    """No working speech engine is installed or the engine failed."""


TTS_ENGINES = ("espeak-ng", "espeak", "pico2wave")


class SpeechEngine:
    def __init__(self, tts_engine: Optional[str] = None, stt_command: Optional[str] = None,
                 stt_model: Optional[str] = None, timeout: int = 120):
        self.tts_engine = tts_engine
        self.stt_command = stt_command or os.getenv("OCTO_STT_COMMAND")
        self.stt_model = stt_model or os.getenv("OCTO_STT_MODEL", "base")
        self.timeout = timeout

    # ---------------- TTS ----------------
    def _tts_binary(self) -> str:
        candidates: List[str] = [self.tts_engine] if self.tts_engine else list(TTS_ENGINES)
        for name in candidates:
            if name and shutil.which(name):
                return name
        raise SpeechUnavailableError(
            f"No TTS engine found (looked for {', '.join(c for c in candidates if c)}). Install espeak-ng.")

    def text_to_speech(self, text: str, output_wav_path: str) -> bool:
        """Write a WAV file. Raises SpeechUnavailableError on failure."""
        binary = self._tts_binary()
        cmd = [binary, "-w", output_wav_path, text] if binary != "pico2wave" else \
              [binary, "-w", output_wav_path, "--", text]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise SpeechUnavailableError(f"{binary} failed: {e}") from e
        if res.returncode != 0 or not os.path.exists(output_wav_path):
            err = res.stderr.decode("utf-8", "replace").strip()[:300]
            raise SpeechUnavailableError(f"{binary} exited with {res.returncode}: {err}")
        return True

    def synthesize(self, text: str, output_wav_path: str) -> str:
        self.text_to_speech(text, output_wav_path)
        return output_wav_path

    # ---------------- STT ----------------
    def speech_to_text(self, audio_file_path: str) -> str:
        """Transcribe an audio file. Raises SpeechUnavailableError when no engine works."""
        if not os.path.isfile(audio_file_path):
            raise FileNotFoundError(audio_file_path)
        if self.stt_command:
            parts = [p.replace("{input}", audio_file_path) for p in shlex.split(self.stt_command)]
            if not any("{input}" in p for p in shlex.split(self.stt_command)):
                parts.append(audio_file_path)
            try:
                res = subprocess.run(parts, capture_output=True, timeout=self.timeout)
            except (OSError, subprocess.TimeoutExpired) as e:
                raise SpeechUnavailableError(f"STT command failed: {e}") from e
            if res.returncode != 0:
                raise SpeechUnavailableError(
                    f"STT command exited with {res.returncode}: {res.stderr.decode('utf-8', 'replace')[:300]}")
            return res.stdout.decode("utf-8", "replace").strip()
        try:
            from faster_whisper import WhisperModel  # type: ignore
            segments, _ = WhisperModel(self.stt_model).transcribe(audio_file_path)
            return " ".join(s.text.strip() for s in segments).strip()
        except ImportError:
            pass
        try:
            import whisper  # type: ignore
            return whisper.load_model(self.stt_model).transcribe(audio_file_path)["text"].strip()
        except ImportError:
            pass
        raise SpeechUnavailableError(
            "No STT engine: set OCTO_STT_COMMAND or install faster-whisper / openai-whisper.")

    def transcribe(self, audio_file_path: str) -> str:
        return self.speech_to_text(audio_file_path)


__all__ = ["SpeechEngine", "SpeechUnavailableError", "TTS_ENGINES"]
