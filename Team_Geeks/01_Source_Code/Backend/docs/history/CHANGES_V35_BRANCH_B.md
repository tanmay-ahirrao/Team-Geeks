# v35: complaints phrased as questions

Base: v34. No schema change, no migration, no new flag.

## Fixed
Chat sent every message under 200 characters ending in "?" to help search, so such a complaint could not be filed.
Now only process questions go there: which department, who is responsible, how or where to file, how long it takes,
which documents are needed (English, Hindi, Marathi, and some romanised forms). A statement followed by a question
goes to filing.

Changed: `app/static/app/js/similar.js`. Added: `tests/test_chat_question_routing.py` (runs the rule in Node).

## Limits
- It is a phrase list. A help question worded some other way goes to the filing chat instead.
- A complaint worded like a process question still opens help, where the "file a complaint" button files it.
- The Marathi and Hindi phrases need checking by a native speaker.
- Seen, not changed: without an AI key, the server drafted a Hindi streetlight complaint under C028 (wrong department).

## Tests
| Full run | Passed | Failed | Skipped |
|---|---|---|---|
| SQLite | 3089 | 0 | 100 |
| PostgreSQL 16 | 3093 | 0 | 96 |

Run file by file because of a command time limit. Not tested: a real browser or phone, voice input, the live AI,
Docker, Kubernetes, the GitHub Actions run.
