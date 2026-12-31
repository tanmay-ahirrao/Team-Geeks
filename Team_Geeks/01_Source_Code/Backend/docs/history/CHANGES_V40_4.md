# v40.4 = v40.3 + PRD Track 4 (landmark routing, false duplicates)

## Problem (reproduced on v40.3, offline)
- "...pothole on the main road near the bus stand..." went to C021 (bus stop). In English, landmarks also
  pulled road, pipe and drain complaints to Transport, Education, Health or C028.
- Information questions could be grouped with real fault reports.

## Changed
- app/services/normalizer.py: without_landmarks() removes "near the <landmark>" phrases (English, Hindi, Marathi),
  only when the rest still names what is wrong.
- app/services/classifier.py: used only when the first answer is school, hospital, bus stop or "unknown".
  The safety guard and stored text always see the full text. Added "road is (badly) damaged" to C001.
- app/services/auto_resolve.py, clustering.py: plain department / time-limit questions are not grouped.
  A complaint phrased as a question still is.
- tests/test_track4_landmarks_duplicates.py (72 tests).
No database, API or app/static/ change. No new package.

## Results
- Tests (SQLite, offline, in 8 batches): 3,381 passed, 0 failed, 100 skipped.
- Routing evaluation, unchanged before and after: dev 67/68, test 65/68, fresh 30/44.
- Landmark matrix (80 sentences): 57/80 before, 65/80 after. The 15 left are "garbage not collected" going to
  C007 (dumping) instead of C006, also without a landmark. Same department (D003).
- 10 new sentences: 8 right. Missed: "महाविद्यालयासमोर रस्ता उखडला आहे" (C028) and
  "रुग्णालयाच्या बाहेर की लाइट खराब है" (C011).

## Limits
- Romanised Hindi/Marathi landmark phrases are not handled.
- Question detection covers only the service words and forms that auto-resolve already recognises.
- Groups already made by older versions are not undone.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
