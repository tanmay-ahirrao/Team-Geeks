# Location Track 1: capture, pin confirmation and storage (apply after recurrence_claim.patch)

## What the citizen sees
Tapping the location button opens a screen (Marathi, Hindi, English):
1. "Are you at the problem spot now?"
2. Yes: the phone reads GPS for up to 20 seconds and keeps the best reading. It stops early at 10 m or better and shows
   a warning if the best is worse than 30 m. No: the citizen places the pin by hand.
3. A map with a draggable pin, a place or landmark search (only when Search is pressed), and an optional landmark box.
   Satellite view appears only when the deployment sets `SATELLITE_TILE_URL`.
4. "Confirm this spot". If GPS is denied or fails, the same map opens for a manual pin. If the map cannot load, the
   reading can still be used but is not recorded as confirmed.

If the location is uncertain (no pin, manual pin, accuracy over 30 m or unknown) and there is no landmark, typed area
or photo, the first Submit press asks for one. A second press always submits, so an emergency is never held up.
The server never refuses a complaint because of its location.

## What is stored (shared format)
`latitude`, `longitude`, `accuracy_m` (existing `location_accuracy_m`), `source`, `confirmed_by`, `landmark`,
`needs_review` (stored as `location_needs_review`, because `needs_review` already belongs to urgency), `captured_at`,
plus `capture_seconds` for field tests.
- `source`: GPS, MANUAL_PIN or PHOTO_EXIF, with `_COARSE` added for protected cases. A manual pin never has an accuracy.
  A "GPS" pin moved more than 3 m from the phone's reading is stored as MANUAL_PIN.
- New table `location_history`: the phone's raw reading and the confirmed pin, added to and never replaced.
- Flagged for review: no position, manual pin, accuracy over 30 m (`LOCATION_MAX_ACCURACY_M`) or unknown, or a photo
  taken more than `PHOTO_PIN_MISMATCH_M` from the pin. A photo never moves the pin.
- Staff case detail shows the new fields. The citizen's own view is unchanged.
- Older app versions still work: their pins are stored as GPS, not marked confirmed.

## Sensitive cases
Only the approximate (about 1 km) area is kept, with no accuracy, landmark, capture time or exact history. This is now
applied again after processing, because a case can be marked sensitive after its exact position was first saved.

## Also changed
- Offline complaints now keep their location (before, it was dropped).
- An unmeasured GPS reading no longer counts as a precise place for the recurrence rule.

## Not covered
- Photos: the citizen app re-encodes photos before upload, which removes their GPS data, so the photo check only
  works for photos sent another way.
- Existing cases are not re-assessed; their review flag starts as false.
- Landmark search and map tiles use the public OpenStreetMap services: check their terms and local coverage.
- Real accuracy is untested. Field tests on real phones are still needed.
