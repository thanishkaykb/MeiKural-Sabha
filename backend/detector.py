"""Automatic head-count for meeting photos.

Model: Ultralytics YOLO11 (COCO-trained), exported to ONNX, class 0 = person. Runs on CPU with
onnxruntime, so it needs no GPU or PyTorch on the server.
Crowd photos have many small, distant people, so the photo is also split into overlapping tiles
(slicing-aided inference); detections from the tiles and the full frame are merged with NMS.
Tightly packed crowds (people standing or sitting shoulder to shoulder, rows of seated villagers) hide most bodies, so a
person detector misses many of them. A second, tiny model (YuNet face detector, MIT licence, opencv_zoo) finds the small
faces in such crowds; any face that is not already the head of a detected person counts as one more person.
No face recognition is done: the models only find "a person" or "a face" and the result is a number. Every face found is
blurred before the photo is stored.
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
FACE_PATH = Path(os.environ.get("SP_FACE_MODEL", Path(__file__).resolve().parent / "models" / "face_detector.onnx"))
FACE_CONF = float(os.environ.get("SP_FACE_CONF", "0.6"))
SURE_FACE = 0.75
_face = None
MODEL_NAME = "YOLO11s person (photo + mirror view) + YuNet face detection (tiled)"


def available() -> bool:
    return MODEL_PATH.exists() and os.environ.get("SP_DISABLE_AI") != "1"


def _load_model_bytes() -> bytes:
    """The stored model keeps its weights as float16 (smaller file) with Cast nodes to float32 built into the graph,
    so onnxruntime loads it as-is. (The `onnx` package is no longer needed at runtime: it added ~30 MB and pushed
    the Vercel function over its size limit.)"""
    return MODEL_PATH.read_bytes()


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


def face_session():
    global _face
    if _face is None and FACE_PATH.exists():
        with _lock:
            if _face is None:
                import onnxruntime as ort
                so = ort.SessionOptions()
                so.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
                _face = ort.InferenceSession(FACE_PATH.read_bytes(), so, providers=["CPUExecutionProvider"])
    return _face


def _letterbox(img: Image.Image):
    w, h = img.size
    r = INPUT / max(w, h)
    nw, nh = max(1, round(w * r)), max(1, round(h * r))
    canvas = Image.new("RGB", (INPUT, INPUT), (114, 114, 114))
    px, py = (INPUT - nw) // 2, (INPUT - nh) // 2
    canvas.paste(img.resize((nw, nh), Image.BILINEAR), (px, py))
    x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return x, r, px, py


def _infer(img: Image.Image, ox=0, oy=0, conf=None):
    x, r, px, py = _letterbox(img)
    out = session().run(None, {session().get_inputs()[0].name: x})[0][0]  # (84, 8400)
    scores = out[4]  # person class
    keep = scores >= (CONF if conf is None else conf)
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


TILE_TALL = float(os.environ.get("SP_TILE_TALL", "0.7"))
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


CONF_PAIR = float(os.environ.get("SP_DET_CONF_PAIR", "0.22"))  # a person seen in both the photo and its mirror image


def _persons(img: Image.Image):
    """Test-time augmentation: people are looked for in the photo and in its mirror image. Someone found in both views is
    accepted at a lower confidence (two independent looks agree), someone found in only one view needs the normal
    confidence. This finds more of the half-hidden people in a crowd without counting anyone twice."""
    w, h = img.size
    a = _persons_once(img, CONF_PAIR)
    b = _persons_once(img.transpose(Image.FLIP_LEFT_RIGHT), CONF_PAIR)
    if len(b):
        b[:, [0, 2]] = w - b[:, [2, 0]]
    if not len(a) or not len(b):
        both = a if len(a) else b
        return both[both[:, 4] >= CONF] if len(both) else both
    iou = _iou_matrix(a, b)
    used_b, out = set(), []
    for i in np.argsort(-a[:, 4]):
        j = int(np.argmax(iou[i])) if iou.shape[1] else -1
        if j >= 0 and iou[i, j] >= 0.5 and j not in used_b:
            used_b.add(j)
            box = (a[i, :4] + b[j, :4]) / 2
            out.append(np.r_[box, max(a[i, 4], b[j, 4])])
        elif a[i, 4] >= CONF:
            out.append(a[i])
    for j in range(len(b)):
        if j not in used_b and b[j, 4] >= CONF:
            out.append(b[j])
    return _nms(np.array(out, np.float32)) if out else np.zeros((0, 5), np.float32)


def _iou_matrix(a, b):
    xx1 = np.maximum(a[:, None, 0], b[None, :, 0]); yy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    xx2 = np.minimum(a[:, None, 2], b[None, :, 2]); yy2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = (xx2 - xx1).clip(0) * (yy2 - yy1).clip(0)
    aa = ((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]))[:, None]; bb = ((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]))[None, :]
    return inter / (aa + bb - inter + 1e-6)


UPSCALE_TO = int(os.environ.get("SP_DET_UPSCALE", "1600"))


def _persons_once(img: Image.Image, conf):
    """Small photos are enlarged first, so that the tiles below see the people at the back at a size the model knows."""
    w, h = img.size
    if max(w, h) < UPSCALE_TO * 0.8:
        k = UPSCALE_TO / max(w, h)
        d = _persons_tiled(img.resize((round(w * k), round(h * k)), Image.BICUBIC), conf)
        if len(d):
            d[:, :4] /= k
        return d
    return _persons_tiled(img, conf)


def _persons_tiled(img: Image.Image, conf):
    w, h = img.size
    dets = [_infer(img, conf=conf)]
    for (x0, y0, x1, y1) in _tiles(w, h):
        d = _infer(img.crop((x0, y0, x1, y1)), x0, y0, conf)
        if len(d):
            # drop partial people cut by an inner tile edge; the neighbouring tile or full frame sees them whole
            m = np.ones(len(d), bool)
            if x0 > 0: m &= d[:, 0] > x0 + 3
            if y0 > 0: m &= d[:, 1] > y0 + 3
            if x1 < w: m &= d[:, 2] < x1 - 3
            if y1 < h: m &= d[:, 3] < y1 - 3
            # a big person in a tile is usually only part of someone the full frame already sees whole
            m &= (d[:, 3] - d[:, 1]) < (y1 - y0) * TILE_TALL
            d = d[m]
        dets.append(d)
    allb = np.concatenate([d for d in dets if len(d)] or [np.zeros((0, 5), np.float32)])
    allb[:, [0, 2]] = allb[:, [0, 2]].clip(0, w)
    allb[:, [1, 3]] = allb[:, [1, 3]].clip(0, h)
    return _nms(allb)


FT = 640  # face model input (fixed)


def _face_tile(tile: Image.Image):
    """YuNet on one tile of at most 640x640 (pasted top-left). Returns [x1,y1,x2,y2,score] in tile pixels."""
    canvas = Image.new("RGB", (FT, FT), (0, 0, 0))
    canvas.paste(tile, (0, 0))
    x = np.ascontiguousarray(np.asarray(canvas, dtype=np.float32)[:, :, ::-1].transpose(2, 0, 1)[None])  # BGR, 0-255
    s = face_session()
    o = dict(zip([v.name for v in s.get_outputs()], s.run(None, {s.get_inputs()[0].name: x})))
    out = []
    for st in (8, 16, 32):
        cols = FT // st
        sc = np.sqrt(o[f"cls_{st}"][0, :, 0].clip(0, 1) * o[f"obj_{st}"][0, :, 0].clip(0, 1))
        k = np.where(sc >= FACE_CONF)[0]
        if not len(k):
            continue
        bb = o[f"bbox_{st}"][0][k]
        cx = (k % cols + bb[:, 0]) * st; cy = (k // cols + bb[:, 1]) * st
        bw = np.exp(bb[:, 2]) * st; bh = np.exp(bb[:, 3]) * st
        out.append(np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2, sc[k]], 1))
    return np.concatenate(out) if out else np.zeros((0, 5), np.float32)


def _faces_tiled(img: Image.Image, sc: float):
    """Faces in 640 px tiles of the photo scaled by sc. Faces cut by an inner tile edge, or too big to fit well in a
    tile, are left to the neighbouring tile or the coarser pass."""
    w, h = img.size
    big = img if sc == 1 else img.resize((max(1, round(w * sc)), max(1, round(h * sc))), Image.BILINEAR)
    W, H = big.size
    step = 512
    xs = list(range(0, max(1, W - FT + 1), step)) or [0]
    ys = list(range(0, max(1, H - FT + 1), step)) or [0]
    if xs[-1] + FT < W: xs.append(W - FT)
    if ys[-1] + FT < H: ys.append(H - FT)
    found = []
    for y in ys:
        for x in xs:
            x1, y1 = min(W, x + FT), min(H, y + FT)
            d = _face_tile(big.crop((x, y, x1, y1)))
            if not len(d):
                continue
            m = (d[:, 2] - d[:, 0]) < 110
            if x > 0: m &= d[:, 0] > 2
            if y > 0: m &= d[:, 1] > 2
            if x1 < W: m &= d[:, 2] < x1 - x - 2
            if y1 < H: m &= d[:, 3] < y1 - y - 2
            d = d[m]
            d[:, [0, 2]] += x; d[:, [1, 3]] += y; d[:, :4] /= sc
            found.append(d)
    return found


def _faces(img: Image.Image):
    """Faces at up to three scales: the whole photo shrunk to 640 (large, close faces), 640 px tiles at 1600 px, and
    640 px tiles at full size up to 4000 px (small faces at the back of a crowd; small photos are enlarged first)."""
    if face_session() is None:
        return np.zeros((0, 5), np.float32)
    w, h = img.size
    L = max(w, h)
    r = FT / L
    found = []
    d = _face_tile(img.resize((max(1, round(w * r)), max(1, round(h * r))), Image.BILINEAR))
    if len(d):
        d[:, :4] /= r; found.append(d)
    fine = min(4000 / L, max(1.0, 1600 / L))
    if L * fine > 2400:
        found += _faces_tiled(img, 1600 / L)
    found += _faces_tiled(img, fine)
    allf = np.concatenate(found) if found else np.zeros((0, 5), np.float32)
    allf[:, [0, 2]] = allf[:, [0, 2]].clip(0, w)
    allf[:, [1, 3]] = allf[:, [1, 3]].clip(0, h)
    return _nms(allf, 0.3, 0.6)


def _match(persons, faces):
    """Each detected person can own at most one face: one whose centre is inside the upper part of the person box and
    which is narrower than the person. Returns a mask of faces that belong to nobody (= extra people)."""
    free = np.ones(len(faces), bool)
    if not len(persons) or not len(faces):
        return free
    fcx = (faces[:, 0] + faces[:, 2]) / 2; fcy = (faces[:, 1] + faces[:, 3]) / 2; fw = faces[:, 2] - faces[:, 0]
    pairs = []
    for i, (x1, y1, x2, y2, _) in enumerate(persons):
        pw, ph = x2 - x1, y2 - y1
        top = y1 + max(ph * 0.6, pw * 0.8)
        ok = (fcx > x1) & (fcx < x2) & (fcy > y1 - 0.1 * ph) & (fcy < top) & (fw < pw * 0.95) & (fw > pw * 0.05)
        hx = (x1 + x2) / 2; hy = y1 + min(ph, pw) * 0.2  # where the head usually is
        for j in np.where(ok)[0]:
            pairs.append((abs(fcx[j] - hx) / pw + abs(fcy[j] - hy) / ph, i, j))
    used = set()
    for _, i, j in sorted(pairs):
        if i in used or not free[j]:
            continue
        used.add(i); free[j] = False
    return free


def detect(img: Image.Image):
    """Returns {"count", "boxes": people [[x1,y1,x2,y2,conf], ...] (persons, then extra people found only by their
    face, marked with a 6th value 1), "faces": every face found [[x1,y1,x2,y2,conf], ...]} in original image pixels."""
    img = img.convert("RGB")
    persons = _persons(img)
    faces = _faces(img)
    free = _match(persons, faces)
    # a lone, unsure face is often a pattern on a wall or a blurred background; in a real crowd many faces are clear,
    # so unsure faces are trusted only when the photo has several clear ones
    crowd = int((faces[:, 4] >= SURE_FACE).sum()) >= 6 if len(faces) else False
    if len(faces):
        keep = free & (faces[:, 4] >= (FACE_CONF if crowd else SURE_FACE))
        sure = faces[faces[:, 4] >= SURE_FACE]
        if len(sure):  # a speck far smaller than the clear faces in the same photo is a pattern, not a person
            keep &= (faces[:, 2] - faces[:, 0]) >= 0.2 * float(np.median(sure[:, 2] - sure[:, 0]))
        extra = faces[keep]
    else:
        extra = faces
    rnd = lambda r: [round(float(v), 1) for v in r[:4]] + [round(float(r[4]), 2)]
    boxes = [rnd(r) for r in persons] + [rnd(r) + [1] for r in extra]
    return {"count": len(boxes), "boxes": boxes, "faces": [rnd(r) for r in faces]}


def count_people(img: Image.Image):
    """Returns (count, boxes) in original image pixels."""
    r = detect(img)
    return r["count"], r["boxes"]
