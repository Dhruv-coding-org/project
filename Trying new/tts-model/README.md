# Kokoro Voice Studio

Local neural text-to-speech web application powered by **Kokoro-82M (ONNX)** and **FastAPI**.

## Features

- **Local Neural TTS:** Runs Kokoro-82M locally on CPU via `onnxruntime` (24 kHz, 16-bit PCM WAV output).
- **Multi-Language Voices:** Supports American English, British English, Spanish, French, Hindi, Italian, Japanese, Portuguese, and Mandarin voices.
- **Voice Blending:** Interpolate any two speaker embeddings with an adjustable blend weight to create custom hybrid timbres.
- **Speed Control & Waveform Preview:** Adjust speaking rate from `0.50x` to `2.00x`, inspect the generated waveform, replay recent session takes, and download `.wav` files.

## Setup & Run

```powershell
cd "Trying new/tts-model"
uv venv .venv --python 3.13
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe setup_models.py
.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:8010` in your browser.
