"""Fake ACE-Step API for developers: lets you test MyVoice Studio's AI buttons
without a GPU. It answers like ACE-Step 1.5 but returns simple tone songs.

    python dev_mock_engine.py          # listens on 127.0.0.1:8001
    python myvoice_server.py           # then open http://localhost:8000
"""
from __future__ import annotations

import io
import math
import os
import struct
import tempfile
import time
import uuid
import wave
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse

app = FastAPI()
TMP = tempfile.mkdtemp(prefix="mock_ace_")
TASKS: dict[str, dict] = {}
LAST: dict = {}


def wrap(data, code=200, error=None):
    return JSONResponse({"data": data, "code": code, "error": error, "timestamp": int(time.time() * 1000), "extra": None})


def tone_song(path: str, seconds: float, base: float) -> None:
    sr = 22050
    frames = bytearray()
    notes = [0, 4, 7, 12, 7, 4]
    for i in range(int(sr * seconds)):
        t = i / sr
        f = base * 2 ** (notes[int(t * 2) % len(notes)] / 12)
        beat = 1.0 if (t * 2) % 1 < 0.08 else 0.0
        v = 0.25 * math.sin(2 * math.pi * f * t) + 0.3 * beat * math.sin(2 * math.pi * 60 * t)
        frames += struct.pack("<h", int(max(-1, min(1, v)) * 32767))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


@app.get("/health")
async def health():
    return wrap({"status": "ok", "service": "mock-ace-step"})


@app.post("/release_task")
async def release_task(request: Request):
    ctype = request.headers.get("content-type", "")
    files = []
    if ctype.startswith("multipart/form-data"):
        form = await request.form()
        fields = {}
        for k, v in form.multi_items():
            if hasattr(v, "read"):
                files.append(k)
            else:
                fields[k] = v
    else:
        fields = await request.json()
    LAST.clear()
    LAST.update({"fields": fields, "files": files})
    tid = str(uuid.uuid4())
    TASKS[tid] = {"t": time.time(), "fields": fields}
    return wrap({"task_id": tid, "status": "queued", "queue_position": 1})


@app.post("/query_result")
async def query_result(request: Request):
    body = await request.json()
    out = []
    for tid in body.get("task_id_list", []):
        task = TASKS.get(tid)
        if not task:
            out.append({"task_id": tid, "status": 2, "result": "[]"})
            continue
        if time.time() - task["t"] < 1.5:
            out.append({"task_id": tid, "status": 0, "result": "[]"})
            continue
        f = task["fields"]
        secs = min(12.0, float(f.get("audio_duration") or f.get("duration") or 8))
        items = []
        for n in range(int(f.get("batch_size", 2))):
            p = os.path.join(TMP, f"{tid}_{n}.wav")
            if not os.path.exists(p):
                tone_song(p, secs, 220 * (1 + n * 0.25))
            items.append({"file": "/v1/audio?path=" + quote(p), "status": 1, "prompt": f.get("prompt", ""),
                          "lyrics": f.get("lyrics", ""), "metas": {"bpm": 100, "duration": secs, "keyscale": "C Major"}})
        import json
        out.append({"task_id": tid, "status": 1, "result": json.dumps(items)})
    return wrap(out)


@app.get("/v1/audio")
async def audio(path: str):
    if not os.path.abspath(path).startswith(TMP):
        return wrap(None, 403, "denied")
    return FileResponse(path, media_type="audio/wav")


@app.get("/debug/last")
async def last():
    return LAST


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)
