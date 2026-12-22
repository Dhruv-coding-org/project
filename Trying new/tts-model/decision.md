# Decision Log & Architecture — Kokoro Voice Studio (`Trying new/tts-model`)

## Overview

Kokoro Voice Studio is a local neural text-to-speech web application built with **Kokoro-82M (ONNX)** and **FastAPI**. It provides an editorial-styled studio interface for synthesizing natural 24 kHz speech locally on CPU without cloud API keys.

## Architecture

- **[setup_models.py](./setup_models.py):** Ensures `kokoro-v1.0.onnx` and `voices-v1.0.bin` are present in `./models/`, downloading them from the official `kokoro-onnx` release if missing.
- **[tts_engine.py](./tts_engine.py):** Wraps `kokoro_onnx.Kokoro` with voice metadata parsing (`VoiceInfo`), speaker embedding interpolation (voice blending), and in-memory 16-bit PCM WAV encoding via `soundfile`.
- **[app.py](./app.py):** FastAPI application serving static assets and REST endpoints (`GET /api/health`, `GET /api/voices`, `POST /api/synthesize`).
- **[static/index.html](./static/index.html), [static/styles.css](./static/styles.css), [static/app.js](./static/app.js):** Frontend studio adhering to the workspace design system (`#F9F8F5` Warm Alabaster canvas, `#FFFFFF` Pure Studio cards, `#1E1E1C` Carbon Ink, `#6E6A63` Weathered Slate, `#B84A28` Terracotta Rust; `Lora` + `Plus Jakarta Sans` + `JetBrains Mono`). Includes Web Audio waveform rendering, voice blending controls, speed adjustment, and session take history.

## Change History / Decision Log

| Date | Change | Rationale |
| :--- | :--- | :--- |
| 2026-12-22 | Initial implementation with `kokoro-onnx`, FastAPI, and editorial studio UI | Selected Kokoro-82M ONNX (`kokoro-onnx`) for fast local CPU inference with bundled `espeakng-loader` (avoiding manual C++ espeak-ng setup on Windows) and support for speaker embedding blending. |
