"""
3-Layer Image Processing & Perceptual Hash Analyzer (adapted from PassItOn_v2).
Uses CPU-light Pillow + NumPy + SciPy (no OpenCV/GPU required):
  Layer 1: Format, Resolution & EXIF Integrity Guard (JPEG/PNG/WebP, dimensions, camera/GPS EXIF)
  Layer 2: Visual Quality Analysis (blur via Laplacian variance, brightness, glare ratio)
  Layer 3: 64-bit Perceptual Hash (2D DCT phash) + Hamming distance for visual duplicate detection
"""
import io
import logging
from typing import Dict, Any, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps
from scipy.fft import dctn
from scipy.ndimage import laplace

logger = logging.getLogger(__name__)

MAX_PHOTO_BYTES = 3 * 1024 * 1024
MAX_PIXELS = 25_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS * 2

BLUR_MIN = 45.0
DARK_MAX = 40.0
BRIGHT_MIN = 225.0
GLARE_MAX = 0.25


def _dms_to_deg(dms, ref: str) -> Optional[float]:
    try:
        d = float(dms[0])
        m = float(dms[1])
        s = float(dms[2])
        deg = d + m / 60.0 + s / 3600.0
        if ref in ("S", "W"):
            deg = -deg
        return round(deg, 6)
    except Exception:
        return None


def _extract_exif(im: Image.Image) -> Tuple[Optional[str], Optional[Tuple[float, float]]]:
    camera = None
    gps = None
    try:
        exif = im.getexif()
        if not exif:
            return None, None
        make = exif.get(271)
        model = exif.get(272)
        if make or model:
            camera = f"{make or ''} {model or ''}".strip()
        gps_ifd = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else None
        if gps_ifd and 2 in gps_ifd and 4 in gps_ifd:
            lat = _dms_to_deg(gps_ifd[2], str(gps_ifd.get(1, "N")))
            lon = _dms_to_deg(gps_ifd[4], str(gps_ifd.get(3, "E")))
            if lat is not None and lon is not None:
                gps = (lat, lon)
    except Exception:
        pass
    return camera, gps


def compute_phash(gray: np.ndarray) -> str:
    """Layer 3: 64-bit perceptual hash using 2D DCT on 32x32 resized grayscale image."""
    pil_small = Image.fromarray(gray.astype(np.uint8)).resize((32, 32), Image.Resampling.BILINEAR)
    small = np.asarray(pil_small, dtype=np.float32)
    low = dctn(small, type=2, norm="ortho")[:8, :8]
    bits = (low > np.median(low)).flatten()
    n = 0
    for b in bits:
        n = (n << 1) | int(b)
    return f"{n:016x}"


def hamming_distance(a: Optional[str], b: Optional[str]) -> int:
    """Bitwise Hamming distance between two 64-bit hex phashes (0 = identical, 64 = unrelated)."""
    if not a or not b:
        return 64
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except ValueError:
        return 64


def measure_quality(gray: np.ndarray) -> Dict[str, float]:
    """Layer 2: Blur (Laplacian variance), mean brightness, and glare ratio."""
    h, w = gray.shape
    target_w = 640
    target_h = max(1, int(h * target_w / max(w, 1)))
    norm = np.asarray(
        Image.fromarray(gray.astype(np.uint8)).resize((target_w, target_h), Image.Resampling.BILINEAR),
        dtype=np.float64,
    )
    blur = float(laplace(norm).var())
    brightness = float(gray.mean())
    glare = float((gray >= 250).mean())
    return {"blur": blur, "brightness": brightness, "glare": glare}


def analyze_image(data: bytes) -> Dict[str, Any]:
    """
    Runs all 3 image processing layers on raw image bytes.
    Soft-fails gracefully on synthetic/truncated test stubs while computing full metrics on real images.
    """
    if len(data) > MAX_PHOTO_BYTES:
        return {"ok": False, "hard": True, "reasons": ["Photo file exceeds 3 MB limit."], "phash": None, "blur": 0.0, "brightness": 0.0, "glare": 0.0}

    # Layer 1: Format, dimensions, EXIF & GPS
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        fmt = im.format
        w, h = im.size
        camera, gps = _extract_exif(im)
        gray = np.asarray(im.convert("L"), dtype=np.float32)
    except Exception:
        return {
            "ok": False,
            "hard": False,
            "reasons": ["Image body could not be decoded for quality/hash analysis."],
            "phash": None,
            "blur": 0.0,
            "brightness": 0.0,
            "glare": 0.0,
            "camera": None,
            "gps": None,
        }

    if w * h > MAX_PIXELS:
        return {"ok": False, "hard": True, "reasons": ["Image resolution exceeds safety limit."], "phash": None, "blur": 0.0, "brightness": 0.0, "glare": 0.0}

    # Layer 2: Blur, brightness, glare
    m = measure_quality(gray)
    reasons = []
    if m["blur"] < BLUR_MIN:
        reasons.append("Photo appears blurry; consider retaking steadily.")
    if m["brightness"] < DARK_MAX:
        reasons.append("Photo is too dark; move to better lighting.")
    if m["brightness"] > BRIGHT_MIN or m["glare"] > GLARE_MAX:
        reasons.append("Photo has excessive brightness or glare.")

    # Layer 3: 64-bit DCT perceptual hash
    ph = compute_phash(gray)

    return {
        "ok": len(reasons) == 0,
        "hard": False,
        "reasons": reasons,
        "format": fmt,
        "width": w,
        "height": h,
        "blur": round(m["blur"], 1),
        "brightness": round(m["brightness"], 1),
        "glare": round(m["glare"], 3),
        "phash": ph,
        "camera": camera,
        "gps": {"lat": gps[0], "lon": gps[1]} if gps else None,
    }


_PIL_FORMAT = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


def strip_metadata(data: bytes, content_type: str) -> bytes:
    """Re-encode an image so EXIF (including GPS), XMP and embedded text chunks are never stored.

    Run AFTER analyze_image(): the analysis reads the original EXIF once (for the pin cross-check) and the stored
    copy carries pixels only. Orientation is applied to the pixels first so the picture still looks right.
    """
    fmt = _PIL_FORMAT.get(content_type)
    if fmt is None:
        raise ValueError("unsupported image type")
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    if fmt == "JPEG" and im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    out = io.BytesIO()
    im.save(out, format=fmt, **({"quality": 90, "optimize": True} if fmt in ("JPEG", "WEBP") else {"optimize": True}))
    return out.getvalue()
