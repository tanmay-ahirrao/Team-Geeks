# Part B - recurrence hint checks the area properly

## Problem
`detect_recurrence` accepted any two areas with a text similarity of 0.70 or more, so "Ward 3" matched "Ward 8"
(0.83) and "Gandhi Nagar" matched "Indira Nagar" (0.75). Marathi and English spellings often scored near 0.

## Change (`app/services/clustering.py`)
`detect_recurrence` now uses `_same_recurrence_area`:
- different ward/sector/plot numbers never match; Devanagari digits and leading zeros are normalised;
- Marathi/Hindi names are matched to English through the gazetteer, common area words (वॉर्ड, नगर, कॉलनी, रोड...)
  and a rough romanisation;
- if only one side has a number ("Shivaji Nagar" and "Shivaji Nagar Ward 3"), the names around it are compared;
- an empty area still matches nothing.

Duplicate detection and `areas_conflict` are unchanged.

## Tests
New `tests/test_recurrence_areas.py`. Full suite, run in four batches: 2866 passed, 98 skipped, 0 failed.

## Deleted
- `fix.py`
- `data/.cache/` (rebuilt automatically when embeddings are next used)

## Limits
- Romanisation is approximate. Unusual spellings not in the gazetteer may be missed, and very similar names
  (one or two letters apart) may still match.
- The citizen-side check was updated later; see `CHANGES_LOOSE_ENDS.md`.
