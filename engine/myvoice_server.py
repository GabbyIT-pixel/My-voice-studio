"""MyVoice Studio server.

Serves the MyVoice Studio web app and safely forwards AI song requests to a
local ACE-Step 1.5 API server (https://github.com/ace-step/ACE-Step-1.5).

    browser  ->  this server (port 8000)  ->  ACE-Step API (127.0.0.1:8001)

Why a proxy instead of calling ACE-Step directly:
  * one address for the app and the AI engine (no browser CORS problems)
  * the public never sees the ACE-Step API key
  * only safe fields are forwarded (no server file paths, no model paths)
  * limits per visitor so one person cannot use up the GPU

Environment variables (all optional):
  ACE_URL                     ACE-Step API address   (default http://127.0.0.1:8001)
  ACE_KEY                     ACE-Step API key, if you set one there
  MYVOICE_HOST / MYVOICE_PORT where this server listens (default 0.0.0.0:8000)
  MYVOICE_ORIGINS             comma list of sites allowed to call /engine (default *)
  MYVOICE_SONGS_PER_HOUR      AI jobs per visitor per hour   (default 20)
  MYVOICE_MAX_SECONDS         longest song a visitor can ask for (default 240)
  MYVOICE_MAX_UPLOAD_MB       largest audio upload            (default 30)
  MYVOICE_GPU_GB              GPU memory in GB (the start scripts detect it); picks the best models

Quality modes (the app sends quality = fast | studio | max; the server picks the settings):
  fast    turbo model, 8 steps, MP3                      seconds per song
  studio  XL turbo on 16 GB+ GPUs (turbo below), WAV     best balance of speed and quality
  max     XL SFT, 64 steps, CFG 8, ADG on 16 GB+ GPUs    slowest, highest quality ACE-Step can make
Stems / AI vocals on a beat / full band use the (XL) base model, which is the only one that can do them.
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

ROOT = Path(__file__).resolve().parent.parent  # the repo folder with index.html
ACE_URL = os.getenv("ACE_URL", "http://127.0.0.1:8001").rstrip("/")
ACE_KEY = os.getenv("ACE_KEY", "")
SONGS_PER_HOUR = int(os.getenv("MYVOICE_SONGS_PER_HOUR", "20"))
MAX_SECONDS = float(os.getenv("MYVOICE_MAX_SECONDS", "240"))
MAX_UPLOAD = int(float(os.getenv("MYVOICE_MAX_UPLOAD_MB", "30")) * 1024 * 1024)
try:
    GPU_GB = float(os.getenv("MYVOICE_GPU_GB", "0") or 0)
except ValueError:
    GPU_GB = 0.0
BIG_GPU = GPU_GB >= 16  # XL (4B) models need about 16 GB (with offload) or 20 GB+
BASE_TASKS = {"lego", "extract", "complete"}

# Fields the public may send to /release_task. Everything else is dropped.
ALLOWED_FIELDS = {
    "prompt", "caption", "lyrics", "thinking", "vocal_language", "audio_format",
    "sample_mode", "sample_query", "use_format", "model", "bpm", "key_scale",
    "time_signature", "audio_duration", "duration", "inference_steps",
    "guidance_scale", "use_random_seed", "seed", "batch_size", "task_type",
    "instruction", "repainting_start", "repainting_end", "chunk_mask_mode",
    "audio_cover_strength", "use_cot_caption", "use_cot_language", "quality",
}
ALLOWED_FILES = {"reference_audio", "src_audio"}
ALLOWED_TASKS = {"text2music", "cover", "repaint", "lego", "extract", "complete"}
PASS_THROUGH = {"query_result", "health", "v1/audio", "v1/models", "format_input"}

app = FastAPI(title="MyVoice Studio")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("MYVOICE_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

_jobs: dict[str, deque] = defaultdict(deque)


def _visitor(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def _error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"data": None, "code": status, "error": message}, status_code=status)


def _ace_headers() -> dict:
    return {"Authorization": f"Bearer {ACE_KEY}"} if ACE_KEY else {}


def _apply_quality(out: dict, quality: str) -> None:
    """Choose model and settings on the server, from ACE-Step's own guidance."""
    task = out.get("task_type", "text2music")
    out.pop("model", None)
    for k in ("inference_steps", "guidance_scale"):
        out.pop(k, None)
    if task in BASE_TASKS:
        out["model"] = "acestep-v15-xl-base" if BIG_GPU else "acestep-v15-base"
        out["inference_steps"] = 64 if quality == "max" else 50
        out["guidance_scale"] = 7.0
    elif quality == "max" and BIG_GPU:
        out["model"] = "acestep-v15-xl-sft"
        out.update(inference_steps=64, guidance_scale=8.0, use_adg=True, shift=3.0)
    elif quality in ("studio", "max") and BIG_GPU:
        out["model"] = "acestep-v15-xl-turbo"
        out["inference_steps"] = 8
    else:
        out["inference_steps"] = 8  # the turbo model is ACE-Step's best 2B model and wants 8 steps
    out["audio_format"] = "mp3" if quality == "fast" else "wav"  # lossless for studio / max


def _clean(fields: dict) -> dict:
    out = {k: v for k, v in fields.items() if k in ALLOWED_FIELDS}
    quality = str(out.pop("quality", "studio")).lower()
    if quality not in ("fast", "studio", "max"):
        quality = "studio"
    _apply_quality(out, quality)
    if out.get("task_type", "text2music") not in ALLOWED_TASKS:
        out["task_type"] = "text2music"
    try:
        out["batch_size"] = max(1, min(2, int(out.get("batch_size", 2))))
    except (TypeError, ValueError):
        out["batch_size"] = 2
    for key in ("audio_duration", "duration"):
        if key in out:
            try:
                out[key] = max(10.0, min(MAX_SECONDS, float(out[key])))
            except (TypeError, ValueError):
                out.pop(key)
    return out


@app.post("/engine/release_task")
async def release_task(request: Request):
    who = _visitor(request)
    now = time.time()
    q = _jobs[who]
    while q and now - q[0] > 3600:
        q.popleft()
    if len(q) >= SONGS_PER_HOUR:
        return _error("You have made a lot of songs this hour. Please try again a bit later.", 429)

    ctype = request.headers.get("content-type", "")
    files = {}
    if ctype.startswith("multipart/form-data"):
        form = await request.form()
        fields = {}
        for key, value in form.multi_items():
            if hasattr(value, "read"):
                if key in ALLOWED_FILES:
                    data = await value.read()
                    if len(data) > MAX_UPLOAD:
                        return _error("That audio file is too big.", 413)
                    files[key] = (value.filename or f"{key}.wav", data, value.content_type or "audio/wav")
            else:
                fields[key] = value
    else:
        try:
            fields = json.loads(await request.body() or b"{}")
        except json.JSONDecodeError:
            return _error("Bad request.", 400)
        if not isinstance(fields, dict):
            return _error("Bad request.", 400)

    fields = _clean(fields)
    async with httpx.AsyncClient(timeout=120) as client:
        if files:
            data = {k: (json.dumps(v) if isinstance(v, (bool, dict, list)) else str(v)) for k, v in fields.items()}
            r = await client.post(f"{ACE_URL}/release_task", data=data, files=files, headers=_ace_headers())
        else:
            r = await client.post(f"{ACE_URL}/release_task", json=fields, headers=_ace_headers())
    if r.status_code == 200:
        q.append(now)
    return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))


@app.get("/engine/caps")
async def caps():
    return {"data": {"gpu_gb": GPU_GB, "xl": BIG_GPU,
                     "studio": "acestep-v15-xl-turbo" if BIG_GPU else "acestep-v15-turbo",
                     "max": "acestep-v15-xl-sft" if BIG_GPU else "acestep-v15-turbo",
                     "edit": "acestep-v15-xl-base" if BIG_GPU else "acestep-v15-base"}, "code": 200, "error": None}


@app.api_route("/engine/{path:path}", methods=["GET", "POST"])
async def engine(path: str, request: Request):
    if path not in PASS_THROUGH:
        return _error("Not available.", 404)
    body = await request.body()
    headers = {"Content-Type": request.headers.get("content-type", "application/json"), **_ace_headers()}
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.request(request.method, f"{ACE_URL}/{path}", params=request.query_params,
                                     content=body if request.method == "POST" else None, headers=headers)
    except httpx.HTTPError:
        return _error("The AI engine is starting or offline. Try again in a minute.", 503)
    return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type"))


STATIC = {"index.html": "text/html", "manifest.json": "application/manifest+json", "sw.js": "text/javascript",
          "icon-192.png": "image/png", "icon-512.png": "image/png",
          "icon-maskable-512.png": "image/png", "apple-touch-icon.png": "image/png", "favicon-32.png": "image/png",
          "logo.svg": "image/svg+xml", "logo-maskable.svg": "image/svg+xml", "cover.png": "image/png"}


@app.get("/")
async def home():
    return FileResponse(ROOT / "index.html", media_type="text/html")


@app.get("/guide/{name}")
async def guide_file(name: str):
    kinds = {"MyVoice-Studio-Guide.mp4": "video/mp4", "poster.jpg": "image/jpeg"}
    if name in kinds and (ROOT / "guide" / name).is_file():
        return FileResponse(ROOT / "guide" / name, media_type=kinds[name])
    return _error("Not found.", 404)


@app.get("/{name}")
async def static_file(name: str):
    if name in STATIC and (ROOT / name).is_file():
        return FileResponse(ROOT / name, media_type=STATIC[name])
    return _error("Not found.", 404)


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("MYVOICE_HOST", "0.0.0.0")
    port = int(os.getenv("MYVOICE_PORT", "8000"))
    print(f"\n  MyVoice Studio is running: open http://localhost:{port} in your browser\n")
    uvicorn.run(app, host=host, port=port)
