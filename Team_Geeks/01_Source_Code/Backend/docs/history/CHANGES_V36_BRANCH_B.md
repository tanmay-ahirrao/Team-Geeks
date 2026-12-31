# v36: saved chat words on the privacy page; demo contacts removed

Base: v35. No schema change, no migration, no new flag.

## Privacy page (Marathi, Hindi, English)
- States that the citizen's own chat words are saved, who can read them and how they are erased.
- Corrected: officers see names or addresses the citizen typed, also in sensitive complaints; a delete-account button
  appears in Profile when the operator switches it on.
- Edited in `scripts/track8_content.py`, then regenerated with `scripts/track8_build_pages.py`.
- No legal text or retention period added. The Marathi and Hindi wording needs a native speaker's check.

## site-config.js blanks (each shows "To be supplied by the team")
`phone`, `email`, `address`, `hours`, `officerName`, `officerRole`, `privacyContact`, `rightsContact`, `termsContact`,
`accessibilityContact`, `governingLaw`, `minAge`, `lastReviewed`

The first ten had demo values, now removed; the last three were already blank.

## Still filled from before: please confirm
`entity`, `helplines` (112, 181, 1098), `responseTimes`, `retention`, `processors`, `sensitiveProcessors`, `hosting`

## For the team to decide
Saved chat words are not masked from officers on sensitive cases. The page says so; the behaviour is unchanged.

## Tests
| Full run | Passed | Failed | Skipped |
|---|---|---|---|
| SQLite | 3092 | 0 | 100 |
| PostgreSQL 16 | 3096 | 0 | 96 |

Added: `tests/test_privacy_chat_words.py`. Run file by file because of a command time limit. Not tested: a real browser
or phone, Docker, Kubernetes, the GitHub Actions run.
