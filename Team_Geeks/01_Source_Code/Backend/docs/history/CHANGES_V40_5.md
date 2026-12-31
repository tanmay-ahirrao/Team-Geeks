# v40.5 = v40.4 + PRD Track 5 (paraphrase and Marathi routing)

## Reproduced on v40.4 (offline, SQLite)
- "Water has not come in Shivaji Nagar Nanded since 3 days": already correct (C004, grouped).
- Some Marathi street light wordings had the right category but stored confidence of about 0.38-0.40, or
  went to C028. They were held and not grouped. (The exact List 8 Marathi sentence was not in the PRD.)
- Cause: the translation step did not know these wordings, so no past case matched.

## Changed
- app/services/normalizer.py: added water phrases and street-qualified light phrases.
- app/services/classifier.py: added street-qualified Marathi/Hindi light phrases to C009.
- tests/test_track5_routing_grouping.py (5 tests).
- No database, API or app/static/ change. No new package.
- Effect: these complaints are now confident enough to be handled automatically.
  A bare "light is off at home" is still held for an officer.

## Results (before -> after: right category with confidence 0.62 or more)
- 10 rewordings, used while fixing: 7/10 -> 10/10.
- 10 further sentences written before editing: 4/10 -> 9/10. Two of the gains (रस्त्यावरील दिवा,
  रस्त्यावरचे दिवे) are word forms added by this change, so they are not independent evidence.
- Grouping of the 10 further sentences: water 4 of 5 in one group, street lights 4 of 5.
- Routing evaluation unchanged: dev 67/68, test 65/68, fresh 30/44.
- Tests: 3,384 passed, 2 failed, 100 skipped. The 2 (tests/security/test_demo_repair.py, log capture)
  pass alone and fail the same way in the same batch on untouched v40.4.

## Still wrong
- "सड़क की बत्तियाँ हफ्ते भर से बंद हैं" goes to C001 (roads) and is handled automatically.
- "Water supply has stopped in our colony since yesterday" routes to C004 but did not join the other
  water reports in the same locality.

## Not tested
PostgreSQL, live Sarvam or Langfuse, Docker, browser, phone.
