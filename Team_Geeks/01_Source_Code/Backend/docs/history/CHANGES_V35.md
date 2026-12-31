# v35: officer search

Base: v34. No schema change, no migration, no new flag, no AI service, no stored search text.

## Added
- Search box in "By Department", and `q=` on `/api/case-view/cases`, `/departments`, `/export.csv`.
- Same permissions and filters as the list. Exact matches first, then "possibly related", each with a reason.
- List, totals, sidebar and CSV come from the same search. CSV gets `match` and `match_reason`.
- `app/services/case_search.py`, `tests/test_case_search.py`, `eval/search_eval.py`, `eval/search/`.

## Changed
- Complaint queue search uses the same engine: 2,000-case cap removed, its CSV button follows the search.
- Confidential cases: found only by exact reference or token; their text is not read by search.
- Translate is now refused (403) on confidential cases, for the complaint and for officer notes.

## Evaluation (44 cases; `python -m eval.search_eval dev|heldout`)
- dev: 25 queries, 105/105 expected cases, 0 wrong (after one fix for the Marathi form कचऱ्याचा).
- held out: 27 queries, 88/102 found, 14 missed, 0 wrong. Not tuned on.
  - "pipeline leakage": missed 3 leaks that do not mention a pipe.
  - "नळ गळती": missed all 8 (the word for tap is required in the complaint).
  - "वजिराबाद": missed 3 cases that say "Vazirabad" (place names are not matched across scripts).
- Limits: one author wrote the cases, queries and word list, so held-out is not blind. Real text will do worse.

## Known limits
- Cross-language matching covers a hand-written list of common civic topics. Other words match literally, or as typos.
- Negation is not understood.

## Speed (SQLite, one core, short synthetic text)
2,000 cases 0.1 s; 10,000 0.6 s; 50,000 2.9 s. Every search and every page scans all cases in scope.

## Proposal for volume (NOT built; needs approval)
| Option | Stored | What it exposes | Effect |
|---|---|---|---|
| A (recommended) | Per case, keyed hashes (HMAC, own key) of its words and topic tags | With the database only: which cases share words, word counts, and common words can be guessed from frequency. With the key too: each case's set of words | Fast. Only candidates are decrypted. Query typos handled by hashing variants; some typos inside complaints would be missed |
| B | Plain searchable text | Anyone with the database or a backup reads the complaints' words | Fastest and simplest; defeats encryption at rest |
| C | Topic tags only | The topic of each case (category is already readable) | Helps topic searches only; names and places still need a full scan |

In all options confidential cases are never indexed, and rows are removed when a case becomes confidential or is erased.

## Tests (SQLite)
3141 passed, 0 failed, 100 skipped. Browser check of the By Department search and CSV download.
Not tested: PostgreSQL, the queue screen in a browser, Excel, concurrent load, Docker.
