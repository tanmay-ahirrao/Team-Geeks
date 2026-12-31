# "This keeps recurring" (apply after demo_passwords.patch)

Urgency rises one level (never above L5, once per case) only when a live case with the same category, at the same
place, was marked resolved within `CLUSTER_RECURRENCE_DAYS` before the report was filed. Otherwise the claim is
recorded for the officer and urgency is unchanged.

Same place: same taluka, and
- both positions usable (not coarse, accuracy 30 m or better or manual): within 50 m;
- otherwise: the same area name (small spelling differences allowed, numbers identical) and similar text.

Not counted: open reports (including the citizen's own duplicates), the historical corpus, resolved cases with no
resolution record, and sensitive cases. The citizen is no longer sent the matched cases' reference numbers.

Settings: `RECURRENCE_RADIUS_M`, `RECURRENCE_MAX_ACCURACY_M`, `RECURRENCE_MIN_SIMILARITY`.
The new Marathi and Hindi messages need a native speaker's check.
