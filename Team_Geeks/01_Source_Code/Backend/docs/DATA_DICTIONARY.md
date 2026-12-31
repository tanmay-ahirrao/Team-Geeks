# Data dictionary: public map and open data

This feature is optional and **off by default** (`PUBLIC_MAP_ENABLED=false`). When it is off, all three routes return 404.
When it is on, no login is needed.

| Route | Returns |
|---|---|
| `GET /api/public/map?months=3` | JSON: map cells and table rows |
| `GET /api/public/open-data.json?months=3` | The same body, as a download |
| `GET /api/public/open-data.csv?months=3` | The table rows as CSV |

`months` accepts only 1, 3 or 12. The default is 3.

## Periods

- A period is that many completed calendar months in India time (IST). The running month is not counted.
- The minimum (`min_cell`) is applied to each month separately. Only the monthly figures that pass are added up.
  A group with 4 complaints in each of two months is not shown at all.
- `PUBLIC_INCLUDE_CURRENT_MONTH` is `false` by default. When `true`, the running month is counted in addition to the
  completed months, under the same minimum. Use it only for a demo: figures that change during the month can be
  compared over time.

## JSON fields

| Field | Type | Meaning |
|---|---|---|
| `months` | integer | Number of completed calendar months asked for |
| `min_cell` | integer | Smallest group that is shown (`PUBLIC_MIN_CELL`, default 5) |
| `cells` | list | Groups for the map, one per square of about 1 km |
| `cells[].lat`, `cells[].lon` | number | Position of the map square, not of any one complaint |
| `cells[].count` | integer | Complaints in the square |
| `cells[].open` | integer | How many of `count` are still open |
| `rows` | list | Groups for the table, one per category and taluka |
| `rows[].category_id` | text | ID from the Category Master, for example `C001` |
| `rows[].category` | text | Category name |
| `rows[].taluka` | text | Taluka |
| `rows[].count` | integer | Complaints in the group |
| `rows[].open` | integer | How many of `count` are still open |

## CSV columns

`category_id,category,taluka,count,open`. The CSV has no map cells.

## What is left out

- Every sensitive case: `identity_mask` set, `SENSITIVE_HOLD` in status or policy verdict, or a sensitive category.
- Reference numbers, complaint text, names, photos, locality, exact points and timestamps.
- For each month, any group smaller than `min_cell`.
- Synthetic history. Only live complaints are counted.

## Reading the figures

- Small groups are dropped, so totals are not district totals. Totals from `cells` and from `rows` need not match.
- A missing group does not mean there were no complaints.
- `count` can be lower than the real number for the period, because months below the minimum are not added.
- The figures are aggregated, but not guaranteed to be anonymous. A table total minus a map square can leave a
  remainder under 5. `open` counts change as cases close, and a case later marked sensitive lowers an old figure.
- Sensitive cases are excluded only if the system recognised them. The keyword safety rules miss most new wording
  (see "Known limits" in `README.md`).
