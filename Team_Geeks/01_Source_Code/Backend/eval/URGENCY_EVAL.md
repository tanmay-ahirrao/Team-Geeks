# Urgency evaluation (labels are DRAFT: the team has not checked them)

    python -m eval.urgency_eval --mode rules
    python -m eval.urgency_eval --mode live      # needs SARVAM_API_KEY

## How the draft labels were made
Written before the first run and not changed since. Points follow the anchors in the assessor prompt
(danger 0/10/20/30/40, people 3/8/14/20, vulnerable 0/10/15, duration 2/6/10/15, service 0/5/10), with the
lowest value for anything the text does not state. Level = PRD band of the sum; life at risk = L6.
Using the assessor's anchors may favour live mode.

## Rules mode, 16 Dec 2026 (no model). Targets NOT met.
| Group | n | Exact | Within one level | Missed emergencies |
|---|---|---|---|---|
| All | 50 | 13 (26%) | 33 (66%) | 8 of 14 |
| English | 17 | 29% | 71% | 2 of 4 |
| Hindi | 17 | 29% | 65% | 3 of 5 |
| Marathi | 16 | 19% | 62% | 3 of 5 |

Median 0.25 s, maximum 0.39 s. PRD targets: no missed emergency, 80% within one level.
Live mode has not been run.

## Not comparable with a fair accuracy study
50 short, author-written complaints, all filed from one locality. An independent check of the labels is still needed.
