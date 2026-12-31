# Place data (optional)

Ward or village, nearby landmark and asset numbers are filled in **only** from files placed here. With no files
the fields stay blank; nothing is guessed. Files are re-read when they change.

| File | Columns / format |
|---|---|
| `wards.geojson` | GeoJSON FeatureCollection of Polygon or MultiPolygon features. `properties.name` is the ward or village name. |
| `landmarks.csv` | `name,latitude,longitude` |
| `assets.csv` | `asset_id,asset_type,latitude,longitude` (poles, valves, transformers and so on) |

Rules
- Use data you trust. A wrong file gives wrong place fields on every case.
- An asset number a citizen types is kept as typed and marked **unverified**. It becomes verified only when the
  same number is in `assets.csv` within `ASSET_VERIFY_M` metres of the pin. Numbers are compared exactly after
  removing spaces, dashes and dots and ignoring case ("SL-045" equals "sl 045", but not "45").
- Place fields are never filled for sensitive cases or for positions that are not usable (coarse, or GPS worse
  than `LOCATION_MAX_ACCURACY_M`).

`landmarks.template.csv` and `assets.template.csv` show the columns and are not read.
