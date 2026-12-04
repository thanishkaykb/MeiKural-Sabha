"""Meeting photo checks: validity, resolution, blur, low light, camera time, location, duplicates,
then automatic person count (detector.py) with the head area of each person blurred before storage.
No face recognition is ever done."""
import hashlib
import io
from datetime import datetime

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ExifTags

from db import IST

MAX_BYTES = 4 * 1024 * 1024  # Vercel allows 4.5 MB per request; the page shrinks bigger photos first
MIN_W, MIN_H = 640, 480
LOW_LIGHT = 55        # mean luminance 0-255
BLUR_VAR = 60.0       # variance of Laplacian on a 512px-wide grey image
DUP_HAMMING = 6       # dHash bits

def dhash(img: Image.Image) -> str:
    g = img.convert("L").resize((9, 8), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    return "%016x" % int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def sharpness(img: Image.Image) -> float:
    g = img.convert("L")
    if g.width > 512:
        g = g.resize((512, max(1, int(g.height * 512 / g.width))))
    a = np.asarray(g, dtype=np.float32)
    lap = -4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]
    return float(lap.var())


def exif_time(img: Image.Image):
    try:
        ex = img.getexif()
        sub = ex.get_ifd(0x8769) if hasattr(ex, "get_ifd") else {}
        raw = sub.get(36867) or ex.get(306)  # DateTimeOriginal, else DateTime
        if not raw:
            return None
        return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=IST).timestamp()
    except Exception:
        return None


def exif_gps(img: Image.Image):
    """(lat, lng) from the photo's GPS tags, or None."""
    try:
        gps = img.getexif().get_ifd(0x8825)
        if not gps or 2 not in gps or 4 not in gps:
            return None

        def deg(v, ref):
            d, m, sec = (float(x) for x in v)
            val = d + m / 60 + sec / 3600
            return -val if ref in ("S", "W") else val
        lat, lng = deg(gps[2], gps.get(1, "N")), deg(gps[4], gps.get(3, "E"))
        if -90 <= lat <= 90 and -180 <= lng <= 180 and (lat, lng) != (0.0, 0.0):
            return round(lat, 6), round(lng, 6)
    except Exception:
        pass
    return None


def distance_m(a, b) -> float:
    import math
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


class PhotoError(ValueError):
    pass


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def stamp(img: Image.Image, lines) -> Image.Image:
    """Burn the count, time and place into a dark strip under the photo, so a saved or shared copy still shows them."""
    w = img.width
    size = max(14, w // 55)
    f = _font(size)
    pad = size // 2
    h = pad * 2 + len(lines) * (size + pad // 2)
    out = Image.new("RGB", (w, img.height + h), (20, 12, 14))
    out.paste(img, (0, 0))
    d = ImageDraw.Draw(out)
    y = img.height + pad
    for i, ln in enumerate(lines):
        d.text((pad, y), ln, fill=(255, 214, 102) if i == 0 else (255, 255, 255), font=f)
        y += size + pad // 2
    return out


def analyse(data: bytes, meeting_start: float, meeting_end: float, existing, taken_hint=None, venue=None, device=None, label=""):
    """existing: iterable of (id, sha256, dhash). device: (lat, lng, accuracy_m) from the uploader's phone, used when the
    photo itself has no GPS. label: panchayat name for the stamp. Returns (jpeg_bytes, report dict)."""
    if not data:
        raise PhotoError("The file is empty.")
    if len(data) > MAX_BYTES:
        raise PhotoError("Photo is larger than 4 MB.")
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        img = Image.open(io.BytesIO(data))
        if img.format not in ("JPEG", "PNG", "WEBP"):
            raise PhotoError("Only JPEG, PNG or WEBP photos are accepted.")
        taken = exif_time(img)
        gps = exif_gps(img)
        img = ImageOps.exif_transpose(img).convert("RGB")
    except PhotoError:
        raise
    except Exception:
        raise PhotoError("This is not a valid image file.")

    flags = []
    w, h = img.size
    if w < MIN_W or h < MIN_H:
        flags.append(f"Low resolution ({w}×{h}); minimum {MIN_W}×{MIN_H}")
    bright = float(np.asarray(img.convert("L"), dtype=np.float32).mean())
    if bright < LOW_LIGHT:
        flags.append("Low light")
    sharp = sharpness(img)
    if sharp < BLUR_VAR:
        flags.append("Blurry")
    if taken is None and taken_hint and 1e9 < taken_hint < 4e9:
        taken = float(taken_hint)
        flags.append("Camera time taken from the phone's file date")
    if taken is None:
        flags.append("No camera timestamp")
    elif not (meeting_start - 30 * 60 <= taken <= meeting_end + 30 * 60):
        flags.append("Timestamp outside meeting time")
    loc_source, acc = ("photo", None) if gps else ("", None)
    if not gps and device and device[0] is not None and device[1] is not None and -90 <= device[0] <= 90 and -180 <= device[1] <= 180:
        gps, loc_source, acc = (round(device[0], 6), round(device[1], 6)), "device", device[2]
    if not gps:
        flags.append("No location")
    dist = None
    if gps and venue and None not in venue:
        dist = distance_m(gps, venue)
        if dist > 1000:
            flags.append(f"Photo taken {dist / 1000:.1f} km from the venue")
    sha = hashlib.sha256(data).hexdigest()
    dh = dhash(img)
    for pid, psha, pdh in existing:
        if psha == sha or hamming(dh, pdh) <= DUP_HAMMING:
            flags.append(f"Possible duplicate of photo #{pid}")
            break

    import detector
    found = detector.detect(img)
    count, boxes = found["count"], found["boxes"]
    regions = []  # privacy: blur the head area of every detected person, and every face found, before saving
    for b in boxes:
        x1, y1, x2, y2 = b[:4]
        if len(b) > 5:  # a person found only by their face: the box is the face
            continue
        regions.append((x1, y1, x2, y1 + (y2 - y1) * 0.25))
    for x1, y1, x2, y2, _ in found["faces"]:
        px, py = (x2 - x1) * 0.25, (y2 - y1) * 0.25
        regions.append((x1 - px, y1 - py, x2 + px, y2 + py))
    for x1, y1, x2, y2 in regions:
        region = (max(0, int(x1)), max(0, int(y1)), min(img.width, int(x2)), min(img.height, int(y2)))
        if region[2] > region[0] + 1 and region[3] > region[1] + 1:
            img.paste(img.crop(region).filter(ImageFilter.GaussianBlur(max(4, (x2 - x1) / 6))), region)

    img.thumbnail((1600, 1600))
    import time as _t
    when = datetime.fromtimestamp(taken if taken else _t.time(), IST).strftime("%d %b %Y, %I:%M %p IST")
    where = f"{gps[0]:.5f}, {gps[1]:.5f}" + (" (phone location)" if loc_source == "device" else " (photo GPS)") if gps else "Location not available"
    img = stamp(img, [f"{count} people counted automatically", f"{when}{'' if taken else ' (upload time)'}",
                      f"{where}{' · ' + label if label else ''}"])
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)  # re-encoding strips EXIF, including GPS
    return out.getvalue(), {
        "width": w, "height": h, "brightness": round(bright, 1), "sharpness": round(sharp, 1),
        "taken_at": taken, "lat": gps[0] if gps else None, "lng": gps[1] if gps else None,
        "distance_m": round(dist) if dist is not None else None, "sha256": sha, "dhash": dh, "flags": flags,
        "count": count, "boxes": boxes, "model": detector.MODEL_NAME, "loc_source": loc_source, "loc_accuracy": acc,
    }
