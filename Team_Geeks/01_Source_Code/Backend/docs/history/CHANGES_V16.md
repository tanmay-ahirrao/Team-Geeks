# v16

- Map tiles: `Referrer-Policy: same-origin` stripped the Referer that OpenStreetMap requires; now `strict-origin-when-cross-origin`.
- Hotspots: 3+ same-category cases within 1 km (distance, no longer fixed grid squares).
- Letter case: hotspot table merges "Vazirabad"/"vazirabad"; CSV taluka filter ignores case; submitted taluka is normalised.
- Sensitive cases: following/staring at a female relative is held; fewer false flags (bus stand, hotel + child park, gang man).
- `python -m scripts.seed_map_demo` adds synthetic located cases (`--remove` deletes them).
- Complaints filed without GPS or photo location still do not appear on the map.
