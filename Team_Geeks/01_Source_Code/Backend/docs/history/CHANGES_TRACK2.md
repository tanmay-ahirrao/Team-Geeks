# Location Track 2: place matching, officer view, corrections, field test (apply after location_track1.patch)

## Matching (distance, accuracy, category)
Positions are compared by `app/services/place_match.py`. All limits are settings (shown with defaults).

| Case | Result |
|---|---|
| Apart by more than `MATCH_SEPARATE_M` (50 m) after allowing for both GPS errors | Separate: not suggested |
| Both GPS accuracies at most `MATCH_AUTO_ACCURACY_M` (15 m) and within `MATCH_AUTO_M` (25 m) | Likely the same: suggested |
| Any other pair with known accuracy | Suggested and marked "Same place? You decide" |
| A pin without GPS accuracy (manual or officer pin) | Within `MATCH_MANUAL_NEARBY_M` (100 m): officer decides; further: separate |
| Asset numbers differ, not both verified | Officer decides (never separated on a citizen's typing) |
| Asset numbers differ, both verified in the asset register | Separate |
| Same asset number, both verified | Likely the same |
| One report has no position | Text and area name only, as before |
| Different category and department | Not grouped unless the text is near-identical (as before) |
| Sensitive case | Never compared or grouped, here or in the citizen's "same problem?" check |

A close position also lifts the place score, so "Station Rd" and "Railway Station" can match; a far one caps
it, so a shared area name no longer groups two different places. A matching photo cannot join separate places.
The same rules apply to the citizen's "is this the same problem?" suggestions.

## No match raises urgency until an officer confirms
Before, a suggested duplicate raised both reports one level at once (and "Add my report" raised the joiner).
Now the new report is held: it is not counted in the group, and when an officer confirms it, it and the first
report each rise one level, once. Recurrence is unchanged and follows its own rule.
The staff list shows "Waiting for confirmation". The three older tests that expected an immediate rise or count now confirm first.

## Place fields (blank unless we supply data)
`ward_or_village`, `nearby_landmark` (within `LANDMARK_RADIUS_M`, 150 m) and `asset_number` come only from files in
`data/places/` (see its README). Nothing ships in them. A citizen-typed asset number is kept as typed and marked
unverified; it is verified only by the same number in `assets.csv` within `ASSET_VERIFY_M` (60 m) of the pin.
Never filled for sensitive cases, or for positions that are not usable (coarse, or GPS worse than 30 m).
The citizen's location screen has an optional "pole or asset number" box.

## Officer view and on-site correction
- `GET /api/grievances/{ref}/location`: position, source, accuracy, review reasons, place fields, history, directions.
- `POST /api/grievances/{ref}/location/correct`: move the pin, or confirm it as is. A note (5+ characters) is required.
- The staff case page has the map: pin, accuracy circle, the citizen's original pin (grey, dashed line), a Directions
  link, Move pin, Confirm as is, satellite toggle (when configured) and the history.
- The citizen's own position is copied aside the first time it moves (`original_*`) and never changed. Every step is added to
  `location_history` and the audit log. A confirmed or corrected position is no longer flagged for review.
- Department rules are the same as for the case itself: own and secondary department; no department is refused.
- Protected cases: only the approximate area is stored and shown, including the correction, the original, the history and
  the directions (which lead to the approximate area). The moved distance is not reported for them.

## Field test
`scripts/field_test.py`: `template` (columns), `export` (measured side from the database, truth blank, protected cases left
out) and `report readings.csv`. The report gives error in metres, share within 10 m, uncertain cases flagged, fixes over 10 m
that were not flagged, capture time, and groups by environment and device. It uses only the rows given: an empty or
template file produces no numbers, and fewer than 50 spots is stated as too few to judge. `docs/field_test_template.csv` is the blank sheet.
`scripts/ui_check_officer_map.py` is the browser check of the officer panel.

## Not covered
- Real accuracy: no field readings exist yet, so no accuracy result is reported anywhere.
- No ward, village, landmark or asset data was supplied, so those fields are blank until you add files.
- Closely spaced reports still need an officer's eye; the limits are proposals to tune after field tests.
- The staff map and landmark search use the public OpenStreetMap services; terms and local coverage are unchecked.
- Cases made before Track 1 have no confirmed-by or capture time; the officer view works them out from what is stored.
