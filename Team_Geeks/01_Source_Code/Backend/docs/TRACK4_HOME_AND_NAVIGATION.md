# Citizen home and navigation (v27.5, Track 4)

## Breakpoints
| Width | Layout |
|---|---|
| below 600px | one column, max 480px, bottom navigation, logo animates from the hero into the header on scroll |
| 600–899px | same, max 720px |
| 900px and up | fixed blue top bar (64px) with logo, navigation, language switch, bell; content max 1200px; no scroll animation |

`DK` in `core.js` mirrors the 900px query. `layout.css` holds every rule for wider screens; its navigation rules start with `body>nav` so they beat the plain `nav` rules in `accessibility.css`, which loads after it.

## Home markup
`.sheet` holds two `.hc` groups. On phones `.hc` is `display:contents` and `order` puts the cards in this order: status, area notice, New complaint, Recent complaints, public figures. From 900px the groups are two columns (left: New complaint, Recent complaints; right: status, notice, figures).

## Recent complaints (`home.js`)
Reads `L` (the list `sync()` loads) and `SY` (idle, loading, ok, err; set in `sync()`). Shows `RCN` = 3 newest. Row click: select the case, open My complaints, reload it.

## Public figures (`reports.js`)
`pub` (Reports) and `pubH` (Home) are filled by one function from `/api/public/stats`.

## Checks
`node scripts/track4_check.mjs <url>` (app started with `RATE_LIMIT_PER_MIN=100000`), and `tests/test_citizen_home.py`.
