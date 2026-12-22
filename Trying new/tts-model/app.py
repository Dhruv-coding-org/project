"""FastAPI server for the local Kokoro-82M neural text-to-speech studio."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from dataclasses import asdict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tts_engine import TTSEngine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

MODEL_DIR = os.getenv("TTS_MODEL_DIR", os.path.join(BASE_DIR, "models"))
if not os.path.isabs(MODEL_DIR):
    MODEL_DIR = os.path.abspath(os.path.join(BASE_DIR, MODEL_DIR))

engine = TTSEngine(models_dir=MODEL_DIR)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine.load()
    yield


app = FastAPI(
    title="Kokoro TTS Studio",
    description="Local neural text-to-speech synthesis powered by Kokoro-82M ONNX.",
    version="1.0.0",
    lifespan=lifespan,
)

STATIC_DIR = os.path.join(BASE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class SynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    voice: str = Field(default="af_heart")
    secondary_voice: str | None = Field(default=None)
    blend_ratio: float = Field(default=0.35, ge=0.0, le=1.0)
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    lang: str | None = Field(default=None)


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/health")
def health_check() -> dict:
    voices = engine.list_voices()
    return {
        "status": "ok",
        "model": "Kokoro-82M (ONNX)",
        "loaded": engine.is_loaded,
        "voice_count": len(voices),
    }


@app.get("/api/voices")
def get_voices() -> dict:
    voices = [asdict(v) for v in engine.list_voices()]
    return {"voices": voices, "count": len(voices)}


@app.post("/api/synthesize")
def synthesize_speech(payload: SynthesizeRequest) -> Response:
    try:
        result = engine.synthesize(
            text=payload.text,
            voice=payload.voice,
            secondary_voice=payload.secondary_voice or None,
            blend_ratio=payload.blend_ratio,
            speed=payload.speed,
            lang=payload.lang,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Synthesis failed: {exc}") from exc

    headers = {
        "X-Audio-Duration": str(result.duration_seconds),
        "X-Generation-Time": str(result.generation_seconds),
        "X-Real-Time-Factor": str(result.real_time_factor),
        "X-Sample-Rate": str(result.sample_rate),
        "Content-Disposition": 'inline; filename="speech.wav"',
    }
    return Response(content=result.wav_bytes, media_type="audio/wav", headers=headers)


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("TTS_HOST", "127.0.0.1")
    port = int(os.getenv("TTS_PORT", "8010"))
    uvicorn.run(app, host=host, port=port)
