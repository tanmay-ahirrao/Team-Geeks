# Sources: which code backs which sentence (Track 8)

"Read in code" = I read the file; nothing here was run against a deployed service. Paths are in the v27.6 tree this track was built on.
A claim that depends on how the service is **deployed** (not on the code) is a placeholder on the page, not a statement.

| Page / topic | Claim | Source |
|---|---|---|
| How it works, stages | Six stage names, exactly as shown in the app | `app/static/app/js/i18n.js` (`stages`, 3 languages); `tests/test_track8_pages.py` checks they appear in i18n.js |
| How it works, stages | A status maps to stage 0/1/3/5 only; stages 2 and 4 are drawn in the timeline but no status makes them the *current* stage ("a stage can be passed without being shown on its own") | `app/static/app/js/session.js` (`STAGE`), `core.js` (timeline) |
| How it works, stages | Sensitive complaints show "Under officer review" instead of the detailed stage | `core.js` (`t.under`), `i18n.js` |
| How it works, filing | Chat, Quick form, microphone (text shown and editable before sending), photo, GPS/pin/landmark | `chat.js`, `quickform.js`, `chat-media.js`, `location.js`, `app/api/endpoints.py` (`/intake/voice`) |
| How it works / Help | Consent is asked before sending; a consent record is stored | `quickform.js` (`consent`), `app/db/models.py` (`Consent`) |
| How it works / Help | Reference number starts with `GRV-` | `app/services/intake_agent.py` (reference_no) |
| How it works, offline | A complaint is queued on the phone only when the network fails, only sent when online AND signed in; photos are not part of the queue | `chat.js` (`queue`, `flushPending`), `quickform.js` |
| How it works, sensitive | Held for an officer, not handled automatically; identity (name, username) and exact location withheld; ~1 km approximate location; not clustered; citizens cannot join | `app/services/policy_gate.py`, `app/services/location.py` (coarsening), `app/services/autonomy.py`, `CHANGES_V26_TRACK_C.md`, `CHANGES_LOCATION_TRACK1.md`, `docs/SECURITY_TRACK13.md` (line 6) |
| How it works, sensitive | **Administrators can read the text of a sensitive complaint** | `docs/SECURITY_TRACK13.md` ("Admin can read the text") |
| How it works, similar | "Similar complaints nearby", add my report / continue new / not the same; own reference number kept; officers see how many are affected; sensitive excluded | `similar.js`, `app/services/` (clustering), `CHANGES_V26_*.md` |
| How it works, AI | Speech to text, translation between mr/hi/en, understanding the text, suggesting category/department/urgency, wording help on request | `app/services/sarvam.py`, `app/agents/`, `chat.js`, `PRD_Agentic_Urgency_Ranking.md` |
| How it works, AI | By fixed rules some ordinary complaints go straight to the department (status IN_PROGRESS, work order), others wait for an officer; **the AI can never close a complaint**; safety rules are in code | `app/services/action_agent.py` (AUTO_HANDLE / TRIAGED), `app/services/autonomy.py` ("may never auto-close"), `app/services/policy_gate.py` ("LLM proposes, code disposes") |
| How it works, AI | Officers can change department and urgency; an officer records RESOLVED | `app/api/endpoints.py` (officer status endpoint, `OFFICER_SETTABLE`), `app/db/models.py` (`OfficerCorrection`) |
| How it works, follow | "My complaints", bell notices, last list shown offline | `complaints.js`, `notifications.js`, `home.js` |
| How it works, resolve | "Was your problem fixed?"; yes records confirmation (CITIZEN_SATISFIED); no reopens with a reason; priority raised; second reopening goes to senior review | `app/api/endpoints.py` (~lines 1160-1215), `complaints.js` |
| Help | No password reset in this version; password change while signed in; admin reset exists | `welcome.js` (no forgot link), `settings.js`, `app/api/account.py`, `CHANGES_V27_4_TRACK_3.md` |
| Help | GPS reading worse than about 30 m (default) is marked uncertain; "move the pin or add a landmark" | `app/core/config.py` (`LOCATION_MAX_ACCURACY_M`), `i18n.js` |
| Help | Photo optional; up to 3 photos of 3 MB; location data removed from the saved photo; photo GPS may place the complaint when no place was shared | `app/api/endpoints.py` (attach limits; `PHOTO_EXIF` fallback ~l.566), `tests/test_photo_privacy.py` |
| Help | Time: no promise; the chat may say "usual target ... a target, not a guarantee"; per-category target days exist but are not shown as a due date | `i18n.js` (`sla`), `app/db/models.py` (`Category.sla_days`), grep of the citizen js (no due date shown) |
| Help | Wrong department: no citizen control; officers correct it; original text never changed | `app/db/models.py` (`OfficerCorrection`), `i18n.js` ("never changed") |
| Help | "Log out on this device" / "Log out on all devices" in Settings > Security; password change ends other sessions | `settings.js` (ST strings), `app/api/account.py` |
| Privacy, collected | username, full name, password hash, role, optional email (one-time code) ; complaint text stored encrypted; language, taluka, locality, landmark, category/department/urgency, status history, officer notes; location + accuracy + source + history; photos (metadata removed) + fingerprint; consent record; ratings; audit and sensitive-access logs | `app/db/models.py` (`User`, `Grievance`, `EncryptedText`, `Attachment`, `Consent`, `CitizenRating`, `AuditLog`, `SensitiveAccessLog`) |
| Privacy, voice | Recording is sent for transcription and not saved by the endpoint | `app/api/endpoints.py` (`/intake/voice`) - read, no write to the database |
| Privacy, IP | Used for rate limiting | `app/main.py` (`guard`), `app/core/ratelimit.py` |
| Privacy, who sees | Citizen only own (others "not found"); officers own department; admins all; other citizens see category/department/count in similar | `app/api/endpoints.py`, `app/core/security.py`, `tests/security/` |
| Privacy, outside services | Sarvam (chat, translate, speech, TTS), Nominatim, OSM tiles loaded by the browser, optional satellite tiles, Langfuse with redaction, optional embeddings API, optional SMTP - **only when the operator configures them; which are active is a placeholder** | `app/services/sarvam.py`, `app/agents/model/client.py`, `app/services/geo.py`, `app/core/observability.py`, `app/nlp/embeddings.py`, `app/core/config.py`, `location.js` |
| Privacy, outside services | Whether sensitive text reaches outside AI services is **unchecked** (placeholder `sensitiveProcessors`) | `docs/security/FINDINGS.md` ("Not tested / not done") |
| Privacy, fonts, tracking | Google Fonts gone; no analytics; no cookies set | `grep` of `app/` for `set_cookie`, `document.cookie`, `gtag`, `analytics` (none, besides staff dashboards); `docs/TRACK1_DESIGN_SYSTEM.md` |
| Privacy, browser storage | Every key: `ss_tok ss_user ss_exp ss_lang ss_theme ss_a11y ss_seen ss_chat:<id> ss_qf:<id> ss_pend:<id>`; staff: `gr_staff_token` in sessionStorage; cache storage | `grep` of `app/static/app/js/*.js`, `welcome.js` (`ss_exp` holds username and message text), `core.js`, `chat.js`, `quickform.js`, `account.js` (`wipeApp`), `app/static/staff*.js` |
| Privacy, rights | No export/delete/correct button for personal data; name and password can be changed | `app/api/account.py` (no such endpoint) |
| Privacy, security list | password hash, encrypted text, login delay and limits, logout here/everywhere, photo checks and re-encoding, role/department access, sensitive-access log | `docs/SECURITY_TRACK13.md`, `app/core/security.py`, `app/services/image_analyzer.py` |
| Privacy, retention | NOT in code or PRD: placeholder `retention` | - |
| Terms | Accounts can be disabled | `app/db/models.py` (`User.is_active`) |
| Offline page | Opens from saved copy after one online visit; login, assistant, voice need internet; queued complaint | `sw.js`, `chat.js`, `home.js` ("Showing the last list that loaded"), `scripts/track8_pages.mjs` offline part |
| Accessibility, today | Large text, high contrast, theme, language, reduced motion, skip link | `accessibility.js`, `accessibility.css`, `theme.js` |
| Contact, emergency | 112 only | PRD; `welcome.js` (`sosT/sosP/sosB`) |
| Error handling | JSON errors stay; 500 HTML only for navigations | `app/main.py` (`guard`), `app/web_pages.py`, `tests/test_track8_errors.py` |

## Found while reading (not fixed here)
1. Stages "Forwarded to department" and "Resolution in progress" are never the current stage for any status (`session.js` `STAGE`).
2. `app/services/intake_agent.py` builds reference numbers as `GRV-2026-...` with the year written in the code.
3. In v27.6 work orders go to a mock webhook and department contact emails are demo values (`Department.contact_email_demo`, `WorkOrder` mock webhook); the pages therefore say "assigns to the department" and make no claim that an outside office receives anything.
4. Administrators can read sensitive complaint text (documented design question in the security notes).
5. Closed app panels are keyboard-reachable (see ACCESSIBILITY_TESTS.md).
