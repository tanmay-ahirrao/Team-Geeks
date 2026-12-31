"""Run the real T11 image checks on synthetic pairs (or your own) in a throwaway SQLite database.

    python -m scripts.measure_photo_evidence                      # synthetic
    python -m scripts.measure_photo_evidence --pairs my_folder    # X_before.jpg + X_after.jpg, genuine pairs only

False flags on genuine pairs and caught reuse are reported separately.
"""
import argparse
import os
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/measure.db"
os.environ["PHOTO_EVIDENCE_ENABLED"] = "true"

import cv2  # noqa: E402

from app.db.models import Attachment, Base, Grievance, PhotoEvidence, User  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.services import photo_evidence as pe  # noqa: E402
from app.services.image_analyzer import analyze_image, hamming_distance, strip_metadata  # noqa: E402
from scripts import photo_evidence_samples as samples  # noqa: E402

LAT, LON = 19.15, 77.32


def _case(db, n, before: bytes) -> Grievance:
    g = Grievance(reference_no=f"GRV-M-{n:05d}", citizen_id=f"c{n}", raw_text="synthetic", taluka="Nanded",
                  locality="X", department_id="D01", latitude=LAT, longitude=LON, status="DISPATCHED")
    db.add(g)
    _photo(db, g, before, "CITIZEN")
    return g


def _photo(db, g, data: bytes, kind: str) -> Attachment:
    a = Attachment(grievance_id=g.reference_no, kind=kind, content_type="image/jpeg",
                   data=strip_metadata(data, "image/jpeg"), phash=analyze_image(data).get("phash"))
    db.add(a)
    db.commit()
    return a


def _check(db, g, after: bytes):
    mine = analyze_image(after).get("phash")      # the older same-case rejection runs before the new checks
    if any(hamming_distance(mine, a.phash) <= 4 for a in
           db.query(Attachment).filter(Attachment.grievance_id == g.reference_no, Attachment.kind == "CITIZEN")):
        return "REFUSED", "", 0.0
    a = _photo(db, g, after, "RESOLUTION")
    start = time.perf_counter()
    pe.evaluate(db, g, a.id, after, analyze_image(after), device={"lat": LAT, "lon": LON, "accuracy": 10})
    took = time.perf_counter() - start
    row = db.get(PhotoEvidence, a.id)
    out = (row.verdict, row.result_json, took)
    db.delete(row)                       # the next variant must not match this one
    db.delete(a)
    db.commit()
    return out


def _table(title, results):
    print(f"\n{title}\n{'variant':40}{'suspicious':>11}{'uncertain':>11}{'matched':>9}{'refused':>9}")
    total = Counter()
    for name, c in results.items():
        total.update(c)
        print(f"{name:40}{c['SUSPICIOUS']:>11}{c['UNCERTAIN']:>11}{c['MATCHED']:>9}{c['REFUSED']:>9}")
    print(f"{'ALL':40}{total['SUSPICIOUS']:>11}{total['UNCERTAIN']:>11}{total['MATCHED']:>9}{total['REFUSED']:>9}")


def main():
    cv2.setNumThreads(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", help="folder of your own genuine pairs")
    ap.add_argument("--scenes", type=int, default=20)
    ap.add_argument("--first-seed", type=int, default=100)
    args = ap.parse_args()
    Base.metadata.create_all(engine)
    db = SessionLocal()
    genuine, caught, times = defaultdict(Counter), defaultdict(Counter), []
    if args.pairs:
        for n, before in enumerate(sorted(Path(args.pairs).glob("*_before.jpg"))):
            after = before.with_name(before.name.replace("_before", "_after"))
            if not after.exists():
                continue
            verdict, detail, took = _check(db, _case(db, n, before.read_bytes()), after.read_bytes())
            genuine[before.stem][verdict] += 1
            times.append(took)
            print(before.stem, verdict, detail)
    else:
        for i in range(args.scenes):
            before, afters = samples.genuine_pairs(args.first_seed + i)
            old = _case(db, 2 * i, samples.jpeg(before))
            for name, img in afters.items():
                verdict, _, took = _check(db, old, samples.jpeg(img))
                genuine[name][verdict] += 1
                if took:
                    times.append(took)
            other = _case(db, 2 * i + 1, samples.jpeg(samples.genuine_pairs(args.first_seed + 500 + i)[0]))
            for name, img in samples.reused(before, args.first_seed + i).items():
                data = samples.jpeg(before) if name == "same file" else samples.jpeg(img, 85)
                for where, target in (("other case", other), ("own case", old)):
                    verdict, _, took = _check(db, target, data)
                    caught[f"{name} ({where})"][verdict] += 1
                    if took:
                        times.append(took)
    _table("GENUINE pairs (suspicious = false flag)", genuine)
    if caught:
        _table("REUSED photos (suspicious = caught)", caught)
    if times:
        print(f"\nchecks: {len(times)}, median {sorted(times)[len(times) // 2]:.2f}s, slowest {max(times):.2f}s, one thread")


if __name__ == "__main__":
    sys.exit(main())
