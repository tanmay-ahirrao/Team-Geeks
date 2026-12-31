"""T11: checks on a resolution ("after") photo. No model. Behind PHOTO_EVIDENCE_ENABLED (default off).

Verdicts: MATCHED, SUSPICIOUS, UNCERTAIN. They inform an officer; nothing here closes, resolves or rejects a case.
Missing data and unclear images give UNCERTAIN, never SUSPICIOUS.

Privacy: coordinates are never stored, only the distance from the complaint. A matching photo is stored by its
attachment id and resolved when shown, so a case that becomes sensitive (or is erased) later is hidden too.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from app.core import roles
from app.core.config import settings
from app.db.models import Attachment, Grievance, PhotoEvidence, User
from app.services import geo, staff_scope, urgency
from app.services.clustering import is_sensitive_case
from app.services.image_analyzer import hamming_distance

logger = logging.getLogger(__name__)

MATCHED, SUSPICIOUS, UNCERTAIN = "MATCHED", "SUSPICIOUS", "UNCERTAIN"
COPY, CHANGED, UNRELATED = "COPY", "CHANGED", "UNRELATED"

PHASH_NEAR = 4            # same limit as the existing "identical photo" rejection
CLOCK_SLACK = timedelta(minutes=15)
CAMERA_TZ = timezone(timedelta(hours=5, minutes=30))   # EXIF time without an offset is read as IST

# image comparison
MAX_SIDE = 800
MIN_INLIERS = 15
MIN_OVERLAP = 0.25        # of the new photo
BLOCK = 16
BLOCK_DIFF = 14.0         # mean grey-level difference that makes a block "different"
COPY_MAX_CLUSTER = 3      # a real change shows as neighbouring different blocks; re-saving leaves scattered ones
COPY_MAX_DIFFERENT = 0.02
COPY_MAX_MEDIAN = 8.0

TEXT = {
    "EXACT_REUSE": "Exactly the same file as an earlier photo.",
    "COPY": "Copy or crop of an earlier photo.",
    "LOOKS_ALIKE": "Looks very like an earlier photo, but a copy could not be confirmed.",
    "SAME_SCENE": "Shows the same scene as the citizen's photo, with changes.",
    "SCENE_UNCONFIRMED": "Could not confirm it shows the same place as the citizen's photo.",
    "NO_BEFORE": "There is no citizen photo to compare with.",
    "CHECK_UNAVAILABLE": "The crop comparison could not run.",
    "UNCLEAR": "The photo is blurred, too dark or too bright.",
    "NEAR": "Uploaded near the complaint location.",
    "FAR": "Uploaded or taken {m} m from the complaint location.",
    "LOCATION_DOUBT": "Distance is {m} m, within the margin of error of the locations.",
    "NO_COMPLAINT_LOCATION": "The complaint has no exact location.",
    "LOCATION_DENIED": "Location permission was not given.",
    "NO_PHOTO_LOCATION": "No upload location was received and the photo carries none.",
    "TIME_CAMERA": "Time order is consistent (capture time from the photo).",
    "TIME_UPLOAD": "The photo has no capture time; only the upload time is known.",
    "BEFORE_COMPLAINT": "Taken before the complaint was filed.",
    "BEFORE_CITIZEN_PHOTO": "Taken before the citizen's photo.",
    "FUTURE_TIME": "The camera time is in the future; its clock may be wrong.",
}
ASK = {
    "SCENE_UNCONFIRMED": "Take another photo from where the citizen's photo was taken.",
    "UNCLEAR": "Take a sharper photo in good light.",
    "LOCATION_DENIED": "Allow location and upload again at the site.",
    "NO_PHOTO_LOCATION": "Allow location and upload again at the site.",
    "NO_BEFORE": "Add a note on the work done.",
}


def enabled() -> bool:
    return bool(settings.PHOTO_EVIDENCE_ENABLED)


def _naive_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def capture_time(data: bytes) -> Optional[datetime]:
    """EXIF capture time as naive UTC. Must be read before metadata is stripped."""
    try:
        ifd = Image.open(io.BytesIO(data)).getexif().get_ifd(0x8769)
        taken = datetime.strptime(str(ifd[36867]).strip("\x00 "), "%Y:%m:%d %H:%M:%S")
        offset = str(ifd.get(36881) or "").strip("\x00 ")
        tz = datetime.strptime(offset, "%z").tzinfo if offset else CAMERA_TZ
        return _naive_utc(taken.replace(tzinfo=tz))
    except Exception:
        return None


def note_citizen_photo(db: Session, att: Attachment, original: bytes) -> None:
    """Keep the two facts that stripping destroys. No commit."""
    if not enabled():
        return
    db.flush()
    db.add(PhotoEvidence(attachment_id=att.id, grievance_id=att.grievance_id,
                         original_sha256=hashlib.sha256(original).hexdigest(), captured_at=capture_time(original)))


# ---------------- image comparison ----------------
def _cv2():
    try:
        import cv2
        return cv2
    except ImportError:          # pragma: no cover - requirements.txt installs it
        return None


def prepare(data: bytes):
    """(grey image, keypoints, descriptors), or None if it cannot be decoded."""
    cv2 = _cv2()
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE) if cv2 else None
    if img is None:
        return None
    scale = MAX_SIDE / max(img.shape)
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    kp, des = cv2.ORB_create(nfeatures=1500).detectAndCompute(img, None)
    return img, kp, des


def compare(new, old) -> str:
    """Align `new` onto `old` with feature matches, THEN compare the pixels of the overlap. A genuine before/after
    pair shares its background, so matching alone says nothing; only the pixels tell a copy from a change."""
    cv2 = _cv2()
    if new is None or old is None or new[2] is None or old[2] is None or len(new[1]) < 2 or len(old[1]) < 2:
        return UNRELATED
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(new[2], old[2], k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < MIN_INLIERS:
        return UNRELATED
    src = np.float32([new[1][m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([old[1][m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    cv2.setRNGSeed(0)                            # the same two photos must always give the same answer
    H, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 3.0)
    if H is None or int(inliers.sum()) < MIN_INLIERS:
        return UNRELATED
    area = float(np.linalg.det(H[:2, :2]))       # a flipped or collapsed fit is not a real alignment
    if not 0.02 < area < 50:
        return UNRELATED
    a, b = new[0], old[0]
    size = (b.shape[1], b.shape[0])
    warped = cv2.warpPerspective(a, H, size)
    mask = cv2.warpPerspective(np.full(a.shape, 255, np.uint8), H, size, flags=cv2.INTER_NEAREST)
    mask = cv2.erode(mask, np.ones((7, 7), np.uint8)) > 0
    in_new = cv2.warpPerspective(np.full(b.shape, 255, np.uint8), np.linalg.inv(H), (a.shape[1], a.shape[0]),
                                 flags=cv2.INTER_NEAREST)
    if (in_new > 0).mean() < MIN_OVERLAP or mask.sum() < 20 * BLOCK * BLOCK:
        return UNRELATED
    x = cv2.GaussianBlur(warped, (0, 0), 1.5).astype(np.float32)
    y = cv2.GaussianBlur(b, (0, 0), 1.5).astype(np.float32)
    x = (x - x[mask].mean()) * (y[mask].std() / max(float(x[mask].std()), 1.0)) + y[mask].mean()   # undo brightness edits
    diff = np.abs(x - y)
    grid = np.full((b.shape[0] // BLOCK, b.shape[1] // BLOCK), -1.0, np.float32)     # -1: outside the overlap
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            r, c = i * BLOCK, j * BLOCK
            if mask[r:r + BLOCK, c:c + BLOCK].all():
                grid[i, j] = diff[r:r + BLOCK, c:c + BLOCK].mean()
    blocks = grid[grid >= 0]
    if not blocks.size:
        return UNRELATED
    changed = (grid > BLOCK_DIFF).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(changed, connectivity=8)
    largest = int(stats[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
    same = (largest <= COPY_MAX_CLUSTER and changed.sum() / blocks.size <= COPY_MAX_DIFFERENT
            and float(np.median(blocks)) <= COPY_MAX_MEDIAN)
    return COPY if same else CHANGED


def _candidates(rows: list, ref: str, phash: Optional[str], same_dept: set, limit: int) -> list:
    """Which earlier photos get the slow comparison: this case's, then near hashes, then the newest ones,
    taking turns between this department and the others. `rows` are (id, grievance_id, phash, kind), newest first."""
    mine = [r for r in rows if r[1] == ref]
    near = sorted((r for r in rows if r[1] != ref and hamming_distance(phash, r[2]) <= 16),
                  key=lambda r: hamming_distance(phash, r[2]))
    taken = {r[0] for r in mine + near}
    rest = [r for r in rows if r[0] not in taken]
    a, b = [r for r in rest if r[1] in same_dept], [r for r in rest if r[1] not in same_dept]
    turns = [r for i in range(max(len(a), len(b))) for r in (a[i:i + 1] + b[i:i + 1])]
    return (mine + near + turns)[:max(limit, len(mine))]


def _image_checks(db: Session, g: Grievance, att: Attachment, original: bytes, unclear: bool) -> tuple:
    out: List[dict] = []
    sha = hashlib.sha256(original).hexdigest()
    rows = (db.query(Attachment.id, Attachment.grievance_id, Attachment.phash, Attachment.kind)
            .filter(Attachment.id < att.id).order_by(Attachment.id.desc()).all())
    exact = {i for (i,) in db.query(PhotoEvidence.attachment_id)
             .filter(PhotoEvidence.original_sha256 == sha, PhotoEvidence.attachment_id < att.id)}
    same_dept = {r for (r,) in db.query(Grievance.reference_no).filter(Grievance.department_id == g.department_id)}
    todo = _candidates(rows, g.reference_no, att.phash, same_dept, settings.PHOTO_EVIDENCE_MAX_COMPARE)
    by_id = {r[0]: r for r in rows}
    todo_ids = [r[0] for r in todo]
    todo_ids += [r[0] for r in rows if hamming_distance(att.phash, r[2]) <= PHASH_NEAR and r[0] not in todo_ids]

    new = prepare(att.data)
    before = [r for r in rows if r[1] == g.reference_no and r[3] == "CITIZEN"]
    scene_seen = False
    for i in sorted(exact):
        if i in by_id:
            out.append({"status": SUSPICIOUS, "code": "EXACT_REUSE", "attachment_id": i})
    for i in todo_ids:
        if i in exact:
            continue
        data = db.query(Attachment.data).filter(Attachment.id == i).scalar()
        if data == att.data:                      # photos stored before this check existed have no original hash
            out.append({"status": SUSPICIOUS, "code": "EXACT_REUSE", "attachment_id": i})
            continue
        result = compare(new, prepare(data)) if new is not None else UNRELATED
        _, ref, phash, kind = by_id[i]
        if result == COPY:
            out.append({"status": SUSPICIOUS, "code": "COPY", "attachment_id": i})
        elif hamming_distance(att.phash, phash) <= PHASH_NEAR:
            out.append({"status": UNCERTAIN, "code": "LOOKS_ALIKE", "attachment_id": i})
        elif result == CHANGED and ref == g.reference_no and kind == "CITIZEN":
            scene_seen = True

    reused = any(r["status"] == SUSPICIOUS for r in out)
    if new is None:
        out.append({"status": UNCERTAIN, "code": "CHECK_UNAVAILABLE"})
    elif not before:
        out.append({"status": UNCERTAIN, "code": "NO_BEFORE"})
    elif scene_seen:
        out.append({"status": MATCHED, "code": "SAME_SCENE"})
    elif not reused:
        out.append({"status": UNCERTAIN, "code": "SCENE_UNCONFIRMED"})
    if unclear:
        out.append({"status": UNCERTAIN, "code": "UNCLEAR"})
    return out, len(todo_ids), len(rows)


# ---------------- location and time ----------------
def location_check(g: Grievance, device: Optional[dict], exif_gps: Optional[dict], denied: bool) -> tuple:
    """(finding, distance in metres or None, source or None). The coordinates are not kept."""
    if g.latitude is None or g.longitude is None or g.identity_mask or (g.location_source or "").endswith("_COARSE"):
        return {"status": UNCERTAIN, "code": "NO_COMPLAINT_LOCATION"}, None, None
    if denied:
        return {"status": UNCERTAIN, "code": "LOCATION_DENIED"}, None, None
    point, source = (device, "DEVICE") if device and geo.valid_coords(device.get("lat"), device.get("lon")) else (None, None)
    if point is None and exif_gps and geo.valid_coords(exif_gps.get("lat"), exif_gps.get("lon")):
        point, source = exif_gps, "PHOTO"
    if point is None:
        return {"status": UNCERTAIN, "code": "NO_PHOTO_LOCATION"}, None, None
    dist = int(round(geo.haversine_m(g.latitude, g.longitude, float(point["lat"]), float(point["lon"]))))
    slack = max(float(point.get("accuracy") or 0), 0) + max(float(g.location_accuracy_m or 0), 0)
    limit = settings.PHOTO_EVIDENCE_MAX_DISTANCE_M
    if dist - slack > limit:
        return {"status": SUSPICIOUS, "code": "FAR", "m": dist}, dist, source
    if dist > limit or slack > limit:
        return {"status": UNCERTAIN, "code": "LOCATION_DOUBT", "m": dist}, dist, source
    return {"status": MATCHED, "code": "NEAR"}, dist, source


def time_check(filed: Optional[datetime], before_taken: Optional[datetime], taken: Optional[datetime],
               now: datetime) -> dict:
    if taken is None:
        return {"status": MATCHED, "code": "TIME_UPLOAD"}
    if taken > now + CLOCK_SLACK:
        return {"status": UNCERTAIN, "code": "FUTURE_TIME"}
    if filed and taken < filed - CLOCK_SLACK:
        # the citizen's own photo can be older than the complaint; an "after" photo cannot
        return {"status": SUSPICIOUS, "code": "BEFORE_COMPLAINT"}
    if before_taken and taken < before_taken - CLOCK_SLACK:
        return {"status": SUSPICIOUS, "code": "BEFORE_CITIZEN_PHOTO"}
    return {"status": MATCHED, "code": "TIME_CAMERA"}


# ---------------- entry points ----------------
def evaluate(db: Session, g: Grievance, attachment_id: int, original: bytes, analysis: dict,
             device: Optional[dict] = None, denied: bool = False, actor: str = "SYSTEM") -> None:
    """Run after the photo is committed. A failure here must never lose the upload: it is recorded as UNCERTAIN."""
    if not enabled():
        return
    ref = g.reference_no
    try:
        att = db.get(Attachment, attachment_id)
        taken = capture_time(original)
        findings, compared, total = _image_checks(db, g, att, original, unclear=not analysis.get("ok", False))
        loc, dist, source = location_check(g, device, analysis.get("gps"), denied)
        before_taken = max((t for (t,) in db.query(PhotoEvidence.captured_at)
                            .join(Attachment, Attachment.id == PhotoEvidence.attachment_id)
                            .filter(PhotoEvidence.grievance_id == ref, Attachment.kind == "CITIZEN") if t), default=None)
        findings += [loc, time_check(g.created_at, before_taken, taken, _naive_utc(datetime.now(timezone.utc)))]
        states = {f["status"] for f in findings}
        verdict = SUSPICIOUS if SUSPICIOUS in states else UNCERTAIN if UNCERTAIN in states else MATCHED
        db.add(PhotoEvidence(attachment_id=attachment_id, grievance_id=ref,
                             original_sha256=hashlib.sha256(original).hexdigest(), captured_at=taken,
                             distance_m=dist, location_source=source, verdict=verdict,
                             result_json=json.dumps({"findings": findings, "compared": compared, "earlier": total})))
        if verdict == SUSPICIOUS:
            urgency.flag(db, g, [urgency.CONFLICT], actor=actor)
        db.commit()
    except Exception as e:                        # noqa: BLE001
        db.rollback()
        logger.warning("photo evidence check failed: %s", type(e).__name__)     # no case details in logs
        try:
            db.add(PhotoEvidence(attachment_id=attachment_id, grievance_id=ref, verdict=UNCERTAIN,
                                 result_json=json.dumps({"findings": [{"status": UNCERTAIN, "code": "CHECK_UNAVAILABLE"}],
                                                         "compared": 0, "earlier": 0})))
            db.commit()
        except Exception:                         # noqa: BLE001
            db.rollback()


def _match_view(db: Session, user: User, ref: str, attachment_id: int) -> Dict[str, Any]:
    row = db.query(Attachment.grievance_id).filter(Attachment.id == attachment_id).first()
    if row is None:
        return {"match": "REMOVED"}
    other = row[0]
    if other != ref and user.role != roles.ADMIN:
        g = db.query(Grievance).filter(Grievance.reference_no == other).first()
        if g is None or other not in staff_scope.allowed_refs(db, user, [other]) or is_sensitive_case(g, db):
            return {"match": "HIDDEN"}
    return {"match": "THIS_CASE" if other == ref else "OTHER_CASE", "reference_no": other, "photo_id": attachment_id}


def view(db: Session, user: User, ref: str) -> Dict[str, Any]:
    """What staff see. The caller has already checked that the user may view `ref`."""
    rows = (db.query(PhotoEvidence).filter(PhotoEvidence.grievance_id == ref, PhotoEvidence.verdict.isnot(None))
            .order_by(PhotoEvidence.attachment_id).all())
    items = []
    for row in rows:
        data = json.loads(row.result_json or "{}")
        findings, ask = [], []
        for f in data.get("findings", []):
            item = {"status": f["status"], "code": f["code"], "text": TEXT[f["code"]].format(m=f.get("m"))}
            if f.get("attachment_id"):
                item.update(_match_view(db, user, ref, f["attachment_id"]))
            findings.append(item)
            tip = ASK.get(f["code"])
            if tip and tip not in ask:
                ask.append(tip)
        items.append({"photo_id": row.attachment_id, "verdict": row.verdict, "findings": findings, "ask_for": ask,
                      "distance_m": row.distance_m, "location_source": row.location_source,
                      "time_source": "PHOTO" if row.captured_at else "UPLOAD",
                      "compared": data.get("compared", 0), "earlier_photos": data.get("earlier", 0)})
    return {"items": items}
