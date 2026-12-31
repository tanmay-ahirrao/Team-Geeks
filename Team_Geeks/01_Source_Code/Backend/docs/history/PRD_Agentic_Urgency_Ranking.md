# PRD: Agentic Urgency and Priority Ranking

**Project:** Shikayat Sarathi  
**Status:** Draft v1

## 1. Problem

Four urgency levels are too coarse, scoring doesn't explain itself, and complaints at the same level aren't ranked by the factors that matter.

## 2. Goals

- Score every complaint into one of six levels, with reasons.
- Keep a ranked queue that updates when new evidence arrives.
- Let officers override any decision.

**Not in this version:** training our own model, or closing complaints automatically.

**Users:** citizens report, officers act on the queue and supervisors handle emergencies.

## 3. Core Rules

### Severity score (100 points)

| Factor | Maximum points |
|---|---|
| Danger to life or safety | 40 |
| People affected | 20 |
| Vulnerable people at risk | 15 |
| Duration of the problem | 15 |
| Essential service disrupted | 10 |

### Levels

| Level | Score |
|---|---|
| L1 Minimal | 0–14 |
| L2 Low | 15–29 |
| L3 Moderate | 30–44 |
| L4 High | 45–59 |
| L5 Severe | 60–74 |
| L6 Emergency | 75–100 |

- **Override:** a confirmed or suspected life-threatening case is L6.
- **Ranking:** sort by level first (L6 to L1), then by rank score within the level, then the older case first.
  - Rank score = severity + 1 per waiting day (max 15) + 2 per extra citizen (max 10).
  - Waiting time and extra citizens never move a case above a higher level.
  - Severity = known factor total, kept inside the score band of the current level.
  - The queue holds open cases, including reopened ones. A confirmed incident appears once, at its highest open member level.

## 4. Five Tracks

| Track | Builds | Done when |
|---|---|---|
| **A. Scoring core** | Six levels, score calculation, safety rules, data migration, `U1`–`U6` tokens | Level boundaries and old tokens pass tests |
| **B. Assessor agent** | Reads text and photo, asks follow-ups, returns factor scores with evidence | Output is valid and missing facts are marked unknown |
| **C. Duplicate and reviewer agents** | Finds repeat reports, challenges doubtful scores | Duplicates count once and doubtful cases reach an officer |
| **D. Queue agent** | Ranking, re-scoring, deadline alerts | Order updates correctly after a new report or delay |
| **E. Dashboard and evaluation** | Queue view, reasons, agent trace, override, test set | Officer can see why and override with a note |

**Shared agreement:** before coding, all tracks fix one output format: `factor_scores`, `level`, `evidence`, `confidence`, `needs_review`.

## 5. Safety and Reliability

- If the AI fails, keyword rules score the case and flag it for review.
- Agents can raise urgency, but only an officer can lower it.
- Sensitive complaints keep identity and location protection.
- Every change is logged.

## 6. Success Measures

- No known emergency in the test set is rated below L6.
- At least 80% of 50 test complaints are within one level of the team's labels.
- Scoring takes under 10 seconds for most complaints.

## 7. Build Order

1. Agree on the output format, then build Track A.
2. Build Tracks B, C, D and E in parallel using sample data.
3. Connect everything and test.
4. Demo: submit a complaint, add a similar report and show it move up the queue with reasons.

## 8. Open Questions

- Who on the team owns each track?
- How much time is there before the demo?

*Note: the targets and weights are proposals to test, not proven values.*
