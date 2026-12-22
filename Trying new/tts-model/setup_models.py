"""Download Kokoro v1.0 ONNX weights and voice embeddings if missing."""

from __future__ import annotations

import os
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(BASE_DIR, "models")

MODEL_FILES = {
    "kokoro-v1.0.onnx": (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
    ),
    "voices-v1.0.bin": (
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
    ),
}


def ensure_models(models_dir: str = MODELS_DIR) -> tuple[str, str]:
    """Ensure model and voice files exist locally, downloading if absent."""
    os.makedirs(models_dir, exist_ok=True)
    for filename, url in MODEL_FILES.items():
        dest = os.path.join(models_dir, filename)
        if not os.path.exists(dest) or os.path.getsize(dest) == 0:
            print(f"Downloading {filename} from {url}...")
            urllib.request.urlretrieve(url, dest)
            print(f"Saved {dest} ({os.path.getsize(dest):,} bytes)")
    return (
        os.path.join(models_dir, "kokoro-v1.0.onnx"),
        os.path.join(models_dir, "voices-v1.0.bin"),
    )


if __name__ == "__main__":
    ensure_models()
    print("Kokoro v1.0 model files are ready.")
