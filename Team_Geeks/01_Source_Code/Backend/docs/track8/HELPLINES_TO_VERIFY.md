# Proposed helpline numbers to VERIFY (not shown on any page)

The only emergency number in the PRD and the code is **112** (the app's welcome screen and every Track 8 page link to `tel:112`).
The numbers below are **proposals from general knowledge, not from the code or the PRD, and NOT verified**. No page shows them.
They go into `helplines` in `app/static/pages/js/site-config.js` only after the team confirms each one at the source below.
`tests/test_track8_placeholders.py` fails if any of them appears on a page without that decision.

| Service | Proposed number | Where to verify |
|---|---|---|
| Police | 100 | Maharashtra Police / Home Department notice; Government of India emergency-response (ERSS) pages |
| Fire | 101 | State fire services directorate; local municipal fire station |
| Ambulance | 102 / 108 | National Health Mission, Maharashtra (which one serves Nanded district) |
| Child helpline | 1098 | Childline India Foundation; Ministry of Women and Child Development |
| Women helpline | 181 (and 1091) | Maharashtra State Commission for Women; Ministry of Women and Child Development |

Also confirm for each: it is free, it works from a mobile phone in the district, and the hours it is staffed.
