"""Automatic head-count for meeting photos.

Model: Ultralytics YOLO11 (COCO-trained), exported to ONNX, class 0 = person. Runs on CPU with
onnxruntime, so it needs no GPU or PyTorch on the server.
Crowd photos have many small, distant people, so the photo is also split into overlapping tiles
(slicing-aided inference); detections from the tiles and the full frame are merged with NMS.
No face recognition is done: the model only finds "a person" and the result is a number.
"""
import os
import threading
from pathlib import Path

import numpy as np
from PIL import Image

MODEL_PATH = Path(os.environ.get("SP_MODEL", Path(__file__).resolve().parent / "models" / "person_detector.onnx"))
INPUT = 640
CONF = float(os.environ.get("SP_DET_CONF", "0.30"))
_session = None
_lock = threading.Lock()
MODEL_NAME = "YOLO11s person detection (tiled)"


def available() -> bool:
    return MODEL_PATH.exists() and os.environ.get("SP_DISABLE_AI") != "1"


def _load_model_bytes() -> bytes:
    """The stored model keeps its weights as float16 (smaller file); expand them back to float32."""
    import onnx
    from onnx import numpy_helper
    m = onnx.load(str(MODEL_PATH))
    for init in m.graph.initializer:
        if init.data_type == onnx.TensorProto.FLOAT16:
            init.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(init).astype(np.float32), init.name))
    return m.SerializeToString()


def session():
    global _session
    if _session is None:
        with _lock:
            if _session is None:
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
                _session = ort.InferenceSession(_load_model_bytes(), so, providers=["CPUExecutionProvider"])
    return _session


def _letterbox(img: Image.Image):
    w, h = img.size
    r = INPUT / max(w, h)
    nw, nh = max(1, round(w * r)), max(1, round(h * r))
    canvas = Image.new("RGB", (INPUT, INPUT), (114, 114, 114))
    px, py = (INPUT - nw) // 2, (INPUT - nh) // 2
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), (px, py))
    x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return x, r, px, py


def _infer(img: Image.Image, ox=0, oy=0):
    x, r, px, py = _letterbox(img)
    out = session().run(None, {session().get_inputs()[0].name: x})[0][0]  # (84, 8400)
    scores = out[4]  # person class
    keep = scores >= CONF
    if not keep.any():
        return np.zeros((0, 5), np.float32)
    cx, cy, bw, bh = out[0][keep], out[1][keep], out[2][keep], out[3][keep]
    s = scores[keep]
    x1 = (cx - bw / 2 - px) / r + ox
    y1 = (cy - bh / 2 - py) / r + oy
    x2 = (cx + bw / 2 - px) / r + ox
    y2 = (cy + bh / 2 - py) / r + oy
    return np.stack([x1, y1, x2, y2, s], 1)


def _nms(b, iou=0.5, ios=0.75):
    """NMS plus removal of boxes mostly inside a higher-scoring box (duplicates across tile seams)."""
    if len(b) == 0:
        return b
    b = b[np.argsort(-b[:, 4])]
    areas = (b[:, 2] - b[:, 0]).clip(0) * (b[:, 3] - b[:, 1]).clip(0)
    keep, alive = [], np.ones(len(b), bool)
    for i in range(len(b)):
        if not alive[i]:
            continue
        keep.append(i)
        xx1 = np.maximum(b[i, 0], b[:, 0]); yy1 = np.maximum(b[i, 1], b[:, 1])
        xx2 = np.minimum(b[i, 2], b[:, 2]); yy2 = np.minimum(b[i, 3], b[:, 3])
        inter = (xx2 - xx1).clip(0) * (yy2 - yy1).clip(0)
        over = inter / (areas[i] + areas - inter + 1e-6)
        small = inter / (np.minimum(areas[i], areas) + 1e-6)
        alive &= ~((over > iou) | (small > ios))
        alive[i] = False
    return b[keep]


TILE, OVERLAP, MAX_TILES = 520, 1.25, 5   # tuned on crowd test images


def _tiles(w, h):
    """Overlapping tiles of about TILE px with 25% overlap; none for small photos."""
    if max(w, h) <= 900:
        return []
    nx = min(MAX_TILES, max(1, round(w / TILE))); ny = min(MAX_TILES, max(1, round(h / TILE)))
    tw, th = int(min(w, w / nx * OVERLAP)), int(min(h, h / ny * OVERLAP))
    out = []
    for j in range(ny):
        for i in range(nx):
            x0 = int(min(max(0, i * w / nx - (tw - w / nx) / 2), w - tw)) if nx > 1 else 0
            y0 = int(min(max(0, j * h / ny - (th - h / ny) / 2), h - th)) if ny > 1 else 0
            out.append((x0, y0, x0 + tw, y0 + th))
    return out


def count_people(img: Image.Image):
    """Returns (count, boxes[[x1,y1,x2,y2,conf], ...]) in original image pixels."""
    img = img.convert("RGB")
    w, h = img.size
    dets = [_infer(img)]
    for (x0, y0, x1, y1) in _tiles(w, h):
        d = _infer(img.crop((x0, y0, x1, y1)), x0, y0)
        if len(d):
            # drop partial people cut by an inner tile edge; the neighbouring tile or full frame sees them whole
            m = np.ones(len(d), bool)
            if x0 > 0: m &= d[:, 0] > x0 + 3
            if y0 > 0: m &= d[:, 1] > y0 + 3
            if x1 < w: m &= d[:, 2] < x1 - 3
            if y1 < h: m &= d[:, 3] < y1 - 3
            d = d[m]
        dets.append(d)
    allb = np.concatenate([d for d in dets if len(d)] or [np.zeros((0, 5), np.float32)])
    allb[:, [0, 2]] = allb[:, [0, 2]].clip(0, w)
    allb[:, [1, 3]] = allb[:, [1, 3]].clip(0, h)
    final = _nms(allb)
    return len(final), [[round(float(v), 1) for v in r[:4]] + [round(float(r[4]), 2)] for r in final]
