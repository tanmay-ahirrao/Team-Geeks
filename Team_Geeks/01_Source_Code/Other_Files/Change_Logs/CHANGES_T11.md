# T11: photo evidence checks (30 Dec 2026)

Built on the handoff copy with both T0B zips applied. Not pushed or deployed.

## Turn it on
`PHOTO_EVIDENCE_ENABLED=true` (default false; off = no checks, no new rows, same responses as before).
Also `PHOTO_EVIDENCE_MAX_COMPARE=40`, `PHOTO_EVIDENCE_MAX_DISTANCE_M=500`.
New dependency: `pip install -r requirements.txt` (adds `opencv-python-headless==5.1.0.95`).

## Migration (check the order when merging)
- revision: `f11a7c2e9d04`
- **down_revision: `d91b4e7c2a35`**
- one new table, `photo_evidence`; no existing table is altered.

## What changed
- `app/services/photo_evidence.py` (new): exact hash, perceptual hash, crop check (ORB alignment, then pixel
  comparison), distance, time order, blur/brightness. Result: matched, suspicious or uncertain.
- Both "after" uploads are checked: officer (`endpoints.py`) and field worker (`field.py`).
- Citizen uploads keep the capture time and a file hash, read before metadata is stripped.
- `staff_app.js` shows the result on the case. `staff_app.js` and `worker.js` send the browser's location.
- Only the distance is stored, never coordinates.
- A match with another department's or a sensitive case's photo shows no photo or reference except to an admin.
- Suspicious cases get the existing "Evidence disagrees" review flag. Uncertain is shown on the case only.
  Nothing is closed, resolved or newly rejected. The worker is told nothing about matches.
- Also: `models.py`, `config.py`, `erasure.py`, `docs/ERASURE.md`, `.env.example`, `requirements.txt`, `constraints.txt`.

## Decide: the OLD duplicate check refuses genuine after photos
Before T11, an after photo whose perceptual hash is within 4 of the citizen's photo on the same case is rejected
(HTTP 422). This was kept as agreed. On 30 synthetic scenes per variant it refused these GENUINE pairs:
same spot with small repair 30/30, same spot with very small repair 30/30, hand-held 7/30, wider angle 0/30.
Option (not done): with the flag on, reject only when the pixel comparison says "copy". On those refused pairs the
pixel rule says "changed" for 37 (hand-held 7, small repair 30) and "copy" for all 30 very small repairs.

## Results on synthetic pairs (30 scenes not used for tuning, seeds 7000+)
Drawn scenes, not photographs. They do not show how often real photos are wrongly flagged.

### False flags on genuine pairs
| Variant | Flagged suspicious | Uncertain | Matched | Refused by old check |
|---|---|---|---|---|
| hand-held | 0 | 0 | 23 | 7 |
| wider angle | 0 | 0 | 30 | 0 |
| same spot, small repair | 0 | 0 | 0 | 30 |
| same spot, very small repair | 0 | 0 | 0 | 30 |

No genuine pair was marked suspicious, but 67 of 120 never reached the new checks.

### Reused photos
Each variant was tried on another case and on its own case (60 tries per row).

| Variant | Suspicious | Refused by old check | Uncertain | Passed as matched (missed) |
|---|---|---|---|---|
| same file | 30 | 30 | 0 | 0 |
| re-saved, smaller | 30 | 30 | 0 | 0 |
| crop 80% | 60 | 0 | 0 | 0 |
| crop 60% | 60 | 0 | 0 | 0 |
| crop 50% without the hole | 56 | 0 | 2 | 2 |
| crop, tilted, brighter | 60 | 0 | 0 | 0 |
| crop 30% | 40 | 0 | 10 | 10 |
| mirrored | 0 | 0 | 60 | 0 |
| **All (480)** | **336** | **60** | **72** | **12** |

Rerun: `python -m scripts.measure_photo_evidence --first-seed 7000 --scenes 30`.
Your own genuine pairs (`X_before.jpg`, `X_after.jpg`): add `--pairs <folder>`.

The first pixel rule marked every same-spot small repair as a copy (seeds 100-119). The rule now also looks at
whether the differing blocks sit together. The table above is from the changed rule on new scenes.

## The comparison limit
Each upload gets the slow comparison against at most 40 earlier photos (more only for this case's own photos and
near-identical hashes): this case first, then similar hashes, then the newest, alternating between this department
and others. Exact files (stored while the flag was on) and near-identical hashes are searched across all photos.
**Can be missed:** a crop, tilt or heavy edit of an older photo outside those 40. The runs above held too few
photos to measure this. Time per check here: median 1.2 s, slowest 2.6 s, one thread (not an i3).

## Other limits
- A repair covering about 0.2% of the picture, shot from the same spot, looks like a copy. About 1% was told apart.
- Mirrored copies are not detected (they show as uncertain).
- An officer uploading from the office, away from the site, is flagged as far from the complaint.
- Browser location can be faked. EXIF times without a zone are read as IST.
- Without EXIF time (common for chat and case-page uploads, which redraw the image) only upload time is known.
- New staff-page text is English only.
- V3 `before_after` and `officer_note` rules are not added (needs T5).

## Tests
New: `tests/test_photo_evidence.py` (20). No existing test was changed.
SQLite, Python 3.12, one process per file: 3641 tests in 156 files: 3540 passed, 1 failed, 100 skipped, 0 errors. The failure is
`test_duplicate_suggestions_order::test_intake_confirm_keeps_tokens_separate_...` (e5 model not in this copy), the same
one as after T0B alone (3621: 3520 passed, 1 failed, 100 skipped).
PostgreSQL 16, 8 related files (photo, erasure, department leaks, field work, tokens): all passed.
Migration upgrade, downgrade and upgrade again: passed on both.

## Not tested
Browser check of the officer and worker pages (JavaScript syntax check only); location prompts on a phone;
real photos; an i3; full suite on PostgreSQL; Docker build; Windows.

## Found, not fixed
- `test_v14_extras::test_complaint_text_is_encrypted_...` can fail at random: the random id in its text sometimes
  looks like a phone number and is removed. It failed once in the first T11 run and passed 3 times alone.
