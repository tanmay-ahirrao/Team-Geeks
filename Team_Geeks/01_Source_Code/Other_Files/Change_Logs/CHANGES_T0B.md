# T0B: token sharing only after officer approval (30 Dec 2026)

No migration. No new flag (this is a bug fix, always on). No existing data is changed. Not pushed or deployed.

## Changed
- Filing: a "join" now only records a SUGGESTED member. The joiner keeps its own GRV number and token.
- report_count (join, suggestions, later matches) = distinct citizens over approved reports only.
- Undo (reject an approved member): the token it was first issued comes back, count and combined work order
  are updated, the group drops to SUGGESTED if no confirmed member remains, priority and deadlines are not
  changed, and both cases are flagged DUP_CHECK with a `duplicate_link_undone` audit row.
  The existing DUP_CHECK code is reused because a new code does not fit the 80-character column.
- Flagging an approved member as sensitive now also removes it from the combined work order.
- Citizen message (mr/hi/en), the unused React form and two API notes no longer say the reports are linked.
- New `scripts/report_unapproved_tokens.py` (report only): `python -m scripts.report_unapproved_tokens`

## Tests
New: `tests/test_unapproved_join.py` (5 tests, no e5 model).
Changed with permission: `test_third_citizen_joins_and_count_goes_to_three` approves both joins, then expects 3.

SQLite, one process per file (155 files): 3621 total, 3519 passed, 2 failed, 0 errors, 100 skipped.

| Failure | Cause |
|---|---|
| test_duplicate_suggestions_order::test_intake_confirm_keeps_tokens_separate_... | Same as baseline: e5 model missing |
| test_similar_translate_tts::test_join_creates_own_reference_counts_once_and_is_idempotent | Expects report_count 2 from an unapproved join, which T0B forbids. Not edited: needs your approval |

Proposed edit for the second test: `report_count"] == 2` to `== 1`, and `i.get("report_count", 2) == 2` to
`i.get("report_count", 1) == 1`. Checked in a scratch copy: that file then passes (24/24).
With the e5 ordering assertions bypassed in a scratch copy, the first file passes (4/4).

PostgreSQL 16, 12 related files only: the same 2 failures, plus 1 teardown error in
test_dup_ai::test_suggests_only_then_officer_confirms (also in the baseline). All others passed.

## Not tested
Full suite on PostgreSQL; browser check of the new messages; React build; the report script on real data.

## Found, not fixed
1. The officer page shows approve/reject only for SUGGESTED members, so undo is API only:
   `POST /api/incidents/members/{member_id}/reject`
2. Rejecting a group's first (root) report leaves the other members on its token. To undo a merge,
   reject the other members.
3. `case_query.py` treats every non-rejected member of a CONFIRMED incident as confirmed, and
   `agents/runtime/detectors.py` counts them, so unapproved suggestions are included there.
4. Confirming or rejecting any duplicate can clear `needs_review` that was set without a review code
   (`urgency.unflag`). This was so before T0B.
5. If the complaint a citizen chose is itself an unapproved member, approval links the new report to
   that group's first report.

## Follow-up (30 Dec 2026)
The proposed edit to `tests/test_similar_translate_tts.py` (`report_count` 2 to 1, lines 89 and 96) was approved and applied.
The failure listed above was recorded before this edit. The file was not rerun after applying it (the full project was not available).
