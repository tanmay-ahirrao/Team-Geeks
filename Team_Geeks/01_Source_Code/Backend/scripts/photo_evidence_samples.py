"""Synthetic before/after street scenes for T11. Drawn, not photographed: no real place or person."""
import io

import cv2
import numpy as np
from PIL import Image

W, H = 1280, 960


def _noise(rng, sigma_cells):
    out = np.zeros((H, W), np.float32)
    for cell, amp in sigma_cells:
        small = rng.normal(0, amp, (H // cell + 1, W // cell + 1)).astype(np.float32)
        out += cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)
    return out


def scene(seed: int):
    """(BGR image, hole rectangle)."""
    rng = np.random.default_rng(seed)
    base = 115 + _noise(rng, [(160, 18), (40, 14), (8, 10), (3, 8)])
    img = np.dstack([base * f for f in rng.uniform(0.85, 1.1, 3)]).clip(0, 255).astype(np.uint8)
    for _ in range(45):                                    # walls, windows, signs
        x, y = int(rng.integers(0, W - 60)), int(rng.integers(0, H // 2))
        cv2.rectangle(img, (x, y), (x + int(rng.integers(15, 160)), y + int(rng.integers(15, 120))),
                      [int(v) for v in rng.integers(20, 235, 3)], -1 if rng.random() < 0.7 else 4)
    for _ in range(350):                                   # stones and litter
        cv2.circle(img, (int(rng.integers(0, W)), int(rng.integers(H // 2, H))), int(rng.integers(2, 9)),
                   [int(v) for v in rng.integers(30, 220, 3)], -1)
    for _ in range(12):
        cv2.line(img, (int(rng.integers(0, W)), int(rng.integers(0, H))), (int(rng.integers(0, W)), int(rng.integers(0, H))),
                 [int(v) for v in rng.integers(10, 245, 3)], int(rng.integers(2, 6)))
    cx, cy = int(rng.integers(400, 880)), int(rng.integers(620, 780))
    rx, ry = int(rng.integers(130, 210)), int(rng.integers(70, 110))
    cv2.ellipse(img, (cx, cy), (rx, ry), float(rng.uniform(-20, 20)), 0, 360, (28, 30, 34), -1)
    cv2.ellipse(img, (cx, cy), (rx // 2, ry // 2), 0, 0, 360, (60, 55, 50), -1)
    return img, (cx - rx - 10, cy - ry - 10, cx + rx + 10, cy + ry + 10)


def repaired(img, hole, seed, size=1.0):
    """The same scene with the hole filled. size < 1 changes only a small part of it."""
    rng = np.random.default_rng(seed + 1000)
    out = img.copy()
    x0, y0, x1, y1 = hole
    cx, cy, hw, hh = (x0 + x1) // 2, (y0 + y1) // 2, int((x1 - x0) * size / 2), int((y1 - y0) * size / 2)
    patch = (70 + _noise(rng, [(6, 9), (3, 7)])).clip(0, 255).astype(np.uint8)
    out[cy - hh:cy + hh, cx - hw:cx + hw] = patch[cy - hh:cy + hh, cx - hw:cx + hw, None]
    return out


def shoot(img, seed, shift=0.03, gain=(0.85, 1.15), noise=4.0):
    """A second, hand-held shot: slightly different viewpoint and light, plus sensor noise."""
    rng = np.random.default_rng(seed + 2000)
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    dst = src + (rng.uniform(-shift, shift, (4, 2)) * [W, H]).astype(np.float32)
    out = cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), (W, H), borderMode=cv2.BORDER_REFLECT)
    out = out.astype(np.float32) * rng.uniform(*gain) + rng.normal(0, noise, out.shape)
    return out.clip(0, 255).astype(np.uint8)


def crop(img, keep, fx=0.5, fy=0.5):
    h, w = img.shape[:2]
    ch, cw = int(h * keep), int(w * keep)
    y, x = int((h - ch) * fy), int((w - cw) * fx)
    return img[y:y + ch, x:x + cw]


def rotate(img, degrees):
    h, w = img.shape[:2]
    return cv2.warpAffine(img, cv2.getRotationMatrix2D((w / 2, h / 2), degrees, 1.0), (w, h))


def jpeg(img, quality=90, taken=None, offset="+05:30") -> bytes:
    out = io.BytesIO()
    im = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    exif = Image.Exif()
    if taken:
        ifd = exif.get_ifd(0x8769)
        ifd[36867], ifd[36881] = taken.strftime("%Y:%m:%d %H:%M:%S"), offset
    im.save(out, "JPEG", quality=quality, exif=exif.tobytes())
    return out.getvalue()


def genuine_pairs(seed):
    """name -> (before, after): the work was really done."""
    img, hole = scene(seed)
    before = shoot(img, seed, shift=0.0, gain=(1, 1))
    return before, {
        "hand-held": shoot(repaired(img, hole, seed), seed + 1),
        "wider angle": shoot(repaired(img, hole, seed), seed + 2, shift=0.08),
        "same spot, small repair": shoot(repaired(img, hole, seed, size=0.45), seed + 3, shift=0.0, gain=(1, 1), noise=3),
        "same spot, very small repair": shoot(repaired(img, hole, seed, size=0.2), seed + 4, shift=0.0, gain=(1, 1), noise=3),
    }


def reused(before, seed):
    """name -> an "after" photo that is really the old photo again."""
    old = cv2.imdecode(np.frombuffer(jpeg(before), np.uint8), cv2.IMREAD_COLOR)
    return {
        "same file": before,
        "re-saved, smaller": cv2.resize(old, None, fx=0.6, fy=0.6),
        "crop 80%": crop(old, 0.8, 0.3, 0.3),
        "crop 60%": crop(old, 0.6),
        "crop 50% without the hole": crop(old, 0.5, 0.1, 0.0),
        "crop, tilted, brighter": cv2.convertScaleAbs(crop(rotate(old, 6), 0.75), alpha=1.15, beta=10),
        "crop 30%": crop(old, 0.3),
        "mirrored": cv2.flip(old, 1),
    }
