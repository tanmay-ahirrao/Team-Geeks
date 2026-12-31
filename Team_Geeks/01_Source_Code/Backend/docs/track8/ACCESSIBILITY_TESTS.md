# Accessibility tests run for Track 8

Tool: axe-core (npm, current at install time) inside headless Chromium 158 (`@sparticuz/chromium`), `scripts/track8_pages.mjs axe`. Full output: `docs/track8/axe-results.json`.

## Information, error and offline pages
96 runs: 7 information pages + the 404 page x 3 languages x {light, manual dark} x {default, large text + high contrast} at 390x844, plus the offline page in Marathi and English.
Result: **0 axe violations.** axe checks colour contrast in the rendered theme, so the dark and high-contrast cases are included.
What axe cannot tell: reading order for a screen-reader user, whether Marathi/Hindi text is understandable, real focus visibility on real devices.

Own checks (`scripts/track8_pages.mjs layout | a11y | behaviour`): every page x 3 languages x {light, OS dark, manual dark} x 4 viewport sizes: no horizontal scroll, `<html lang>` matches, one `h1`, body text >= 16 px, no console errors. Large text x high contrast x 3 themes x 3 languages on all pages at 360x640 and 1280x800. Skip link first and working, every focusable has a >= 2 px outline and is >= 44 px high, FAQ with Enter/Space, language switch by keyboard without reload.

## The app screens (not changed by this track, measured because the Accessibility page talks about them)
Same tool, signed-out welcome screen, Home, Settings (light and dark), My complaints, at 390x844:
- axe: `region` (content outside landmarks) on welcome and every screen; `aria-dialog-name` serious (notices and Quick form panels have no name); `aria-allowed-role` minor (same panels); `color-contrast` serious x4 on Home (language pill and heading area); `page-has-heading-one` on Settings and My complaints; `label-content-name-mismatch` serious x6 on the timeline steps.
- Keyboard: the closed Quick form, notices and chat panels sit off-screen but are not inert: 33 of the first 60 Tab stops landed inside them. Links (skip link, staff link, Call 112) show only the browser's default 1 px `auto` outline.
- Size: Quick form text fields 358x38 px and checkboxes 13x13 px.
These became the "Gaps found in testing" list on `/accessibility` (in three languages).

## Not tested
Screen readers (NVDA, TalkBack, VoiceOver), real phones, real users, browsers other than Chromium, forced-colours mode, zoom to 400 %, Hindi/Marathi text-to-speech.
