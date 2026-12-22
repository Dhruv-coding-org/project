"""Kokoro-82M ONNX text-to-speech engine wrapper with voice metadata and blending."""

from __future__ import annotations

import io
import os
import time
from dataclasses import dataclass

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

from setup_models import ensure_models

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LANG_MAP: dict[str, tuple[str, str]] = {
    "a": ("en-us", "American English"),
    "b": ("en-gb", "British English"),
    "e": ("es", "Spanish"),
    "f": ("fr-fr", "French"),
    "h": ("hi", "Hindi"),
    "i": ("it", "Italian"),
    "j": ("ja", "Japanese"),
    "p": ("pt-br", "Portuguese"),
    "z": ("cmn", "Mandarin Chinese"),
}


@dataclass(frozen=True)
class VoiceInfo:
    id: str
    name: str
    language_code: str
    language_name: str
    gender: str


@dataclass(frozen=True)
class SynthesisResult:
    wav_bytes: bytes
    sample_rate: int
    duration_seconds: float
    generation_seconds: float
    real_time_factor: float


def _parse_voice_id(voice_id: str) -> VoiceInfo:
    """Parse Kokoro voice naming convention (e.g. af_heart -> American English, Female, Heart)."""
    prefix = voice_id[:1]
    gender_code = voice_id[1:2]
    lang_code, lang_name = LANG_MAP.get(prefix, ("en-us", "Other"))
    gender = "Female" if gender_code == "f" else "Male" if gender_code == "m" else "Neutral"
    raw_name = voice_id.split("_", 1)[1] if "_" in voice_id else voice_id
    display_name = raw_name.replace("_", " ").title()
    return VoiceInfo(
        id=voice_id,
        name=display_name,
        language_code=lang_code,
        language_name=lang_name,
        gender=gender,
    )


class TTSEngine:
    """Manages the Kokoro ONNX session and synthesizes WAV audio."""

    def __init__(self, models_dir: str | None = None) -> None:
        self.models_dir = models_dir or os.path.join(BASE_DIR, "models")
        self._kokoro: Kokoro | None = None
        self._voices: list[VoiceInfo] = []

    def load(self) -> None:
        """Load the ONNX model and voice embeddings into memory."""
        if self._kokoro is not None:
            return
        model_path, voices_path = ensure_models(self.models_dir)
        self._kokoro = Kokoro(model_path, voices_path)
        voice_ids = sorted(self._kokoro.voices.keys())
        self._voices = [_parse_voice_id(vid) for vid in voice_ids]

    @property
    def is_loaded(self) -> bool:
        return self._kokoro is not None

    def list_voices(self) -> list[VoiceInfo]:
        self.load()
        return self._voices

    def synthesize(
        self,
        text: str,
        voice: str = "af_heart",
        secondary_voice: str | None = None,
        blend_ratio: float = 0.5,
        speed: float = 1.0,
        lang: str | None = None,
    ) -> SynthesisResult:
        """Synthesize speech from text and return WAV bytes plus timing metrics."""
        self.load()
        assert self._kokoro is not None

        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Input text cannot be empty.")
        if not 0.5 <= speed <= 2.0:
            raise ValueError("Speed must be between 0.5 and 2.0.")

        available = self._kokoro.voices
        if voice not in available:
            raise ValueError(f"Unknown voice '{voice}'.")

        resolved_lang = lang or _parse_voice_id(voice).language_code

        if secondary_voice and secondary_voice != voice:
            if secondary_voice not in available:
                raise ValueError(f"Unknown secondary voice '{secondary_voice}'.")
            ratio = float(np.clip(blend_ratio, 0.0, 1.0))
            style_primary = self._kokoro.get_voice_style(voice)
            style_secondary = self._kokoro.get_voice_style(secondary_voice)
            voice_input: str | np.ndarray = (
                style_primary * (1.0 - ratio) + style_secondary * ratio
            )
        else:
            voice_input = voice

        start = time.perf_counter()
        samples, sample_rate = self._kokoro.create(
            cleaned,
            voice=voice_input,
            speed=speed,
            lang=resolved_lang,
        )
        elapsed = time.perf_counter() - start

        buffer = io.BytesIO()
        sf.write(buffer, samples, sample_rate, format="WAV", subtype="PCM_16")
        wav_bytes = buffer.getvalue()

        duration = len(samples) / float(sample_rate) if sample_rate else 0.0
        rtf = elapsed / duration if duration > 0 else 0.0

        return SynthesisResult(
            wav_bytes=wav_bytes,
            sample_rate=sample_rate,
            duration_seconds=round(duration, 2),
            generation_seconds=round(elapsed, 2),
            real_time_factor=round(rtf, 3),
        )
