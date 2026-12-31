# Nanded District Intelligent Grievance Redressal System (HackFusion 4.0)

An agentic, multi-lingual (Marathi, Hindi, English) grievance intake and automated redressal platform designed for the District Administration of Nanded (Maharashtra).

> **v2:** login with three role panels (Citizen / Government Officer / Admin), JWT auth, department-scoped officers,
> PostgreSQL-ready, rate limiting, Docker + Gunicorn, supervised autonomous scheduler, and hybrid retrieval. See **DEPLOY.md**. Run tests with `pytest tests -q`.

**Guiding Architectural Principle:** *"The LLM proposes, code disposes"* — safety policies, category rules, and auto-resolution gates are deterministic, strictly auditable, and backed by independent semantic guardrails.

---

> **v14 additions:** admin **Demo console**, citizen **area notices**, **accessibility** switches and **encryption at rest** for complaint text - see `CHANGES_V14.md`.

## 🌟 Key Features

1. **Official Dataset Compliance (`utf-8-sig` Ingestion)**
   - Ingests official `grievance_category_master.csv` (30 categories: `C001`–`C030`), `department_directory.csv` (20 departments: `D001`–`D020`), and `mock_grievance_history.csv` (800 English cases across all 16 Nanded talukas).
   - Robust UTF-8 BOM handling avoids crashes on official government exports.

2. **Multilingual Vernacular Normalizer & RAG Bridge (`app/services/normalizer.py`)**
   - Solves the language gap: The 800-case history corpus is English-only, but citizens file complaints in **Marathi, Hindi, English**, or code-mixed dialects.
   - Vernacular stem-mapping translates and enriches citizen text with English domain vocabulary before BM25 search, so Marathi and Hindi complaints can find English precedents. Match quality varies; no similarity level is guaranteed.

3. **Semantic Safety Guard (`app/services/safety_guard.py`)**
   - Operates independently from category classification to intercept life, dignity, and legal hazards:
     - `C017`: Women safety / harassment (*eve-teasing, girls followed near bus stands, छेडछाड, छेड़छाड़*)
     - `C018`: Child safety / protection (*child labor, minor beaten at tea stall/dhaba, बालमजुरी, बच्चे को पीटना*)
     - `C010`: Exposed wire / electrical hazards (*live hanging wire, sparking, shock risk, उघडी तार, करंट*)
     - `C026`: Immediate public safety / weapons (*knives, armed goons, extortion, धमकी, खंडणी*)
     - `C030`: Confidential medical records (*HIV status, medical privacy leaks, गुप्त रोग अहवाल*)
   - **Rule:** a complaint the guard recognises as sensitive gets `SENSITIVE_HOLD` and is never auto-handled or auto-closed. It does not recognise every one: see the safety evaluation below, where fresh examples were often sent to human review instead of held.

4. **Conversational Multilingual Intake (Module 01)**
   - Interactive intake turns in **Marathi, Hindi, and English**.
   - Powered by Sarvam AI (`sarvam-105b` chat + Saaras STT; override with `SARVAM_CHAT_MODEL` / `SARVAM_STT_MODEL`).
   - Validation gate screens out spam or keyboard mashing.
   - Detects missing location and asks polite follow-ups in the citizen's native language.
   - Explicit **Citizen Confirmation Gate** before tickets are registered.

5. **Deterministic Safety Policy Gate (Module 02)**
   - Category Master is the sole source of truth.
   - `AUTO_HANDLE` dispatches work orders and notifications; the system never closes a case by itself. An officer marks it Resolved and the citizen can confirm or dispute that.
   - Identity masking (`ANONYMOUS_PROTECTED`) on all sensitive or escalated grievances.

6. **Suggested Duplicate Incident Grouping (Module 04)**
   - Groups related complaints by: Semantic similarity + Taluka/Locality + 15-day rolling time window.
   - **Zero Silent Merging**: Every grievance keeps its own unique reference number (`GRV-2026-XXXX`), notifications, and status timeline.
   - Incident clusters are **suggested** and require human officer confirmation.

7. **Predictive SLA Breach Intelligence (Module 05)**
   - Calculates historical turnaround duration for each category and factors in department backlog load.
   - Raises pre-emptive `SLAAlert` **before the deadline** if breach risk reaches `SLA_ALERT_THRESHOLD` (default 0.60).
   - Surfaces department bottleneck analytics and chronic recurrence hotspots for administrators.

8. **Citizen Dispute Loop (Module 07 / PRD R25)**
   - Citizens can dispute any resolution. Disputing immediately reopens the ticket as `DISPUTED_REOPENED` at a higher urgency level (at least L4; a second dispute goes to at least L5).

9. **Observability & PII Redaction (Module 08)**
   - Langfuse trace per complaint with spans for Intake, Retrieval, Policy Gate, and Action execution.
   - Automatic **PII Redaction Layer** strips phone numbers, Aadhaar IDs, and complainant identifiers before sending spans to public trace logs.

---

## 🚀 How to Run Locally

### Prerequisites
- Python 3.12 (the pinned versions are tested on it)
- Activated virtual environment

```bash
pip install -r requirements.txt

# Start backend server + background worker (two terminals)
cp .env.example .env
python -m scripts.prestart
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# In a second terminal:
python -m app.worker
```

Open your browser at: `http://localhost:8000`
- **Citizen Portal**: Interactive chat and voice complaint filing with 1-click test scenarios.
- **Nodal Officer Console**: Queue with policy verdicts, confidence bars, and RAG precedents.
- **Supervisor Insights**: Pre-emptive SLA alerts, duplicate incident clusters, and live audit logs.
- **API Swagger Docs**: `http://localhost:8000/docs`

---

## 🧪 Running Unit & Integration Tests

```bash
pytest tests/ -v
```

**Test Suite & Evaluation Coverage (`python -m eval.run` -> `eval/REPORT.md`):**
- **Independent Held-Out Intake (`eval/intake_heldout.jsonl`, 60 new complaints):**
  - Offline fallback category accuracy: **86.7% (52/60)** across English (83.3%), Marathi (83.3%), Hindi (75.0%), Latin-script Marathi/Hindi (100%), and noisy/edge cases (91.7%).
  - Sensitive recall on this set: **17/17** detected. The developers wrote the set; it is not a real-world figure.
- **Hybrid Case Memory LOO (`eval/retrieval_loo.py`, 800 rows):**
  - Top-1 / Top-5 category accuracy: **1.000 / 1.000** (note: reflects template-based synthetic CSV; Hybrid RRF + char n-grams + locality boosting improves resilience on paraphrased queries).
- **Duplicate Detection Calibration (`eval/duplicate_pairs.py`, 64 pairs):**
  - Calibrated threshold `0.52` (Precision `1.000`, Recall `0.969–1.000` on 32 positive + 32 hard-negative pairs).
- **Delay Prediction Backtest (`eval/delay_backtest.py`, chronological 70/30 split, 496 resolved rows):**
  - Old heuristic (B1): Brier `0.4363`, ROC AUC `0.5722`, F1@0.60 `0.325`.
  - Logistic Regression (active): Brier `0.2128`, ROC AUC `0.6484`, F1@0.60 `0.610`.
- **Autonomous Workflow Demo:** run `python -m scripts.demo_autonomy` to see the idempotent escalation ladder, outbox notifications, and human-approval queue.

> **Honesty & Limits:** The 800-case history CSV is synthetic, notification channels default to `ConsoleProvider` unless SMTP is configured, and offline intake accuracy reflects the deterministic fallback when `SARVAM_API_KEY` is unset.


## Citizen app (Shikayat Sarathi)
The served citizen app is plain HTML, CSS and JavaScript in `app/static/app/` (`index.html`, `css/`, `js/`), with no build step.
It calls the same `/api` as everything else. The service worker is served at `/sw.js`. `frontend/` holds an older React
version that is not served; building it writes to `frontend/dist/` only.

## Voice and location (citizen app)
- **Voice (Marathi / Hindi / English):** the mic records audio in the browser and sends it, together with the language the citizen
  selected, to `POST /api/intake/voice` (Sarvam Saaras, `language_code` = `mr-IN` / `hi-IN` / `en-IN`). The citizen always sees and can edit the
  transcript before it is used. If Sarvam is unavailable the next tap uses the browser's own speech recognition (Chrome/Edge/Android) or the citizen types.
- **Location:** the pin button captures GPS, `GET /api/geo/resolve` suggests the taluka and locality (best-effort reverse geocoding),
  and the coordinates are stored with the complaint (`latitude`, `longitude`, `location_accuracy_m`, `location_source`). Officers get an
  "Open map" link in `/staff`. Positions outside the district are ignored; sensitive (identity-hidden) cases keep only a ~1 km position.
  Browsers allow mic and GPS only on HTTPS or `localhost`.
- Testing GPS from another city: Chrome DevTools -> More tools -> Sensors -> Location -> custom `19.1383, 77.3210` (Nanded).

## Staff workspace
`/staff` - officers and admins: searchable, filterable, paginated queue (urgency / due / newest), sensitive-case banner, escalate / in-progress / resolve,
inline admin re-route, duplicate clusters, approvals, SLA alerts, users, audit log. Staff tokens live in `sessionStorage`.

## Incident token (hybrid)
Format: `DEPT-AREA-CAT-URGENCY-DATE-SERIAL`, e.g. `PWD-431601-C001-U3-20261209-482`.
- Built **once** per root complaint; SERIAL is the root complaint's database id, so tokens are unique.
- URGENCY is urgency *at creation*. Live priority, live report count (`incident_report_count`) and the refined geohash are database values, not part of the token.
- A complaint that joins an incident adopts its token once (audited as `adopt_incident_token`); if an officer rejects the grouping it gets its own token back (`release_incident_token`).
- Uploading a GPS photo refines `geohash` only; it never rebuilds the token.
- `parse_token()` reads the current format and the legacy `...-DATE-F{n}` format.


## Similar complaints, translation and voice output (v5)
See `CHANGES_V5_SIMILAR_TRANSLATE_TTS.md`. Before a complaint is filed the citizen app asks `POST /api/grievances/similar`; if an open, nearby,
similar complaint exists the citizen can add their report to it (they still get their own reference number) or continue as new. AI replies have
*Listen* (`POST /api/tts`) and *Translate* (`POST /api/translate`) controls; both need `SARVAM_API_KEY` and degrade to plain text when unavailable.
Run `pytest tests -q` after pulling this version.

## Guarded triage agent and write tools (Parts A and B)

The orchestrator now runs a real, guarded agent loop (`app/services/agent_loop.py`) followed by a guarded write phase
(`app/services/agent_write.py`). The model only **proposes one JSON action per step**; code validates (Pydantic), guards,
executes and logs it.

| Setting | Default | Meaning |
|---|---|---|
| `AGENT_PLANNER_MODE` | `auto` | `auto` = use the model if configured, else fixed order. `llm` = require the model (outage is reported as `fixed_fallback`). `fixed` = never call it. |
| `AGENT_MAX_STEPS` | 6 | Triage steps. A step cap can never skip retrieval, the duplicate check or the policy gate. |
| `AGENT_MODEL_CALL_BUDGET` | 3 | Model calls per complaint in total (intake excluded), shared by triage and the write phase. |
| `AGENT_PLANNER_TIMEOUT_SECONDS` | 6 | Per planner call. |
| `AGENT_MAX_WRITE_STEPS` | 5 | Write-phase steps; required writes are completed by code if the cap is hit. |

* **Triage tools**: `search_cases`, `refine_search` (once, only when retrieval is WEAK/MEDIUM), `get_category_policy`,
  `find_categories`, `check_duplicates` (read-only scan; the suggestion is still written by the existing clustering step and
  always waits for an officer), `assess_policy` (the existing deterministic gate), `escalate_to_human` (AUTO_HANDLE ->
  HUMAN_REVIEW only, rule `RULE_AGENT_ESCALATION`), `finish` (only after retrieval, duplicate check and policy).
* **The model can never** set a verdict, change a category flag, or resolve/close anything: those tools do not exist, and
  an unknown tool is blocked and replaced by the next required step. A final invariant re-runs the gate and restores it if an
  outcome were ever less cautious.
* **Planner source is visible**: the response carries `agent.planner_mode` (`llm`, `fixed`, `fixed_fallback`),
  `planner_reason`, `model_calls` and per-step `source` (`llm`, `code_default`, `fixed`, `fixed_fallback`, `guard`).
  Sensitive-looking complaints are never sent to the planning model (`sensitive_case_no_model`).
* **Spans** (`Agent_Step_n_<tool>`, `Write_Step_n_<tool>`, `Agent_Loop_Summary`) hold tool names, case ids, scores, rule ids and
  counts only. No complaint text, no refine query (only its length), no other citizen's data.
* **Write tools** (after the gate): `assign_department` (category department, or the secondary department found by the existing
  mixed-department detector; never a transfer for SENSITIVE_HOLD), `create_work_order` (AUTO_HANDLE only, after assignment),
  `send_status_update(template_id)` (fixed templates in mr/hi/en; an outcome message needs AUTO_HANDLE; held and review cases get
  only a neutral acknowledgement; free text is rejected). Every write and every blocked attempt is audited with actor `AI_AGENT`.
  Notifications stay simulated.
* `public_trace_link` is `null` unless Langfuse is really connected (the old demo URL was an invented link).

## Chatbot reliability (Part C)

Rules live in `app/services/chat_guard.py` (server) and the citizen page (client). Language rule: the selected interface language
is the default; a turn written clearly in another supported script is mirrored; mixed-script turns get the interface language;
the reply script must match the reply language or a fixed translated sentence replaces it.

| Case | Behaviour | Checked by |
|---|---|---|
| AI chat call fails or takes longer than 25 s | Translated banner, chat closes, Quick form opens with everything typed | browser (`ui_check.py`), `test_model_exception_gives_ai_unavailable_signal_not_a_500` |
| Filing with no AI at all | Works (`/grievances/submit` has no model dependency) | `test_filing_works_with_no_ai_at_all` |
| Empty input | Ignored in the page; API answers in the chosen language | browser, `test_empty_input_is_answered_in_the_selected_language` |
| 5,000-character input | Text stays in the box, unchanged; translated "too long (max 2,000)" | browser, `test_5000_char_input_gets_a_translated_message_not_a_422` |
| Spam / same message repeatedly | Send is blocked while a request is in flight; the third identical message gets a translated nudge | `test_repeated_message_is_nudged_not_processed_again` |
| Wrong-language model reply | Replaced by a fixed sentence in the selected language and script | `test_wrong_language_model_reply_is_replaced_by_the_selected_language` |
| Mixed Marathi/English text | Interface language is used; Latin-only reply for English UI, never Devanagari | `test_mixed_script_message_uses_the_interface_language` |
| Sensitive-looking message | One calm translated message: an officer will review, no outcome promised; replies asking for Aadhaar/OTP/password/bank are never shown | `test_sensitive_message_gets_calm_officer_review_reply` (mr/hi/en), `test_a_model_reply_that_asks_for_aadhaar_or_otp_is_never_shown` |
| One question at a time | Only the first question of a reply is kept | `test_only_one_question_is_asked_at_a_time` |
| Duplicate complaint / retry | Same idempotency key files once; the key is saved per user until the server confirms | `test_same_idempotency_key_files_once`, browser |
| Leave halfway, come back | Chat and draft are saved per user in localStorage and restored after a refresh | browser (`leave_and_return`) |
| Network loss while filing | Saved on the device (no reference number is invented), sent automatically when online, filed once | browser (`offline_queue`) |

References, statuses and dates are shown only when the server returned them. With no data the page shows "—", not a demo value.

## Citizen app redesign (Part D)

No build step, no new CDN (files listed under "Citizen page layout" below). Language pill and nav indicator move with `transform`.
Background fades blue to `#F6FAFC` over the first 320 px (opacity only); `prefers-reduced-motion` applies the final state.
Button green is `#0F7F5A` (5.0:1 with white); text on the mint/ice surfaces uses `#0A5C40` (7.2:1); `#15966A` is only for dots,
lines and icons. Only the current-stage dot pulses; skeletons are static.

**Status to stage mapping** (one function, `STAGE`/`stageOf` in the page; no database status added):

| Backend status | Stage shown |
|---|---|
| RECEIVED | 1 Registered |
| TRIAGED, SENSITIVE_HOLD | 2 Reviewed |
| IN_PROGRESS, ESCALATED, DISPUTED_REOPENED | 4 Under investigation (stage 3 Forwarded is shown done: assignment happens with this move) |
| RESOLVED, CITIZEN_SATISFIED | 6 Resolved |

Stage 5 "Resolution in progress" has no status of its own, so it is merged with stage 4: it stays "upcoming" while work is in
progress and completes with Resolved. Skipped stages borrow the date of the next real transition; stages with no transition show
no date. Sensitive cases show only "Under officer review" for stages 2 to 5.

Verification: `python scripts/ui_check.py http://127.0.0.1:8000` (needs Playwright + Chromium). It writes `docs/screenshots/` and
`docs/ui_check_results.json`.

## Maps, equity, CSV and officer tools (v9)
- **Admin -> Map & Equity:** complaint map (~1 km cells coloured overdue / open / resolved), **hotspots** (>= 3 cases of one
  category within ~1 km in 14 days, dashed ring) and a **taluka equity table** (open, overdue, average resolution time; a
  taluka is flagged SLOW only with >= 5 resolved cases and an average > 1.5x the district median). Leaflet is bundled in
  `app/static/vendor/leaflet`; map tiles come from OpenStreetMap.
- **Case panel:** "Open map" link, **nearby open cases** within 500 m (officers see only their department; sensitive cases
  are never listed), a warning when the photo's own GPS is far from the shared pin (a flag for humans, never an automatic
  rejection), **Translate to English** for Marathi/Hindi complaints, and a button that translates the officer's note into
  the citizen's language (review before saving). Translation uses the same layer as `/api/translate` (numbers and
  reference numbers are protected; the original text is never changed).
- **CSV exports** (UTF-8 with BOM so Marathi/Hindi open correctly in Excel; cells starting with = + - @ are neutralised):
  `GET /api/export/grievances.csv?status=&taluka=&days=` (staff, department-scoped, includes coordinates, location flag,
  language, sensitive, overdue), `GET /api/export/equity.csv` and `GET /api/export/hotspots.csv` (admin).
- **Exact taluka from official boundaries (recommended):** save a GeoJSON FeatureCollection (Polygon/MultiPolygon, lon/lat,
  one name property such as `taluka`/`TEHSIL`/`name`) to `app/data/taluka_boundaries.geojson` or set `GEO_BOUNDARIES_PATH`.
  When present it decides the taluka offline and exactly; otherwise reverse geocoding suggests one.

See `CHANGES_V9.md` for what was merged and fixed. Tests: `pytest tests -q`.

## Quality, safety evaluation and privacy controls (v11)

**Safety evaluation** (`python -m eval.safety_eval`, also run in CI and locked by `tests/test_safety_eval.py`).
The sets in `eval/data/` are written by the developers, **not labelled by officers**. They check invariants and give a rough
recall; they do not measure real-world accuracy. Replace and extend them with officer-labelled complaints.

| Set | Size | Used to change the guard? | Result |
|---|---|---|---|
| sensitive (5 categories, en/mr/hi, romanised, obfuscated, buried) | 52 | yes, after the first run found 9 misses | 52/52 held (in-sample: a regression guard, not an accuracy figure) |
| benign, incl. words like "Shivaji" and "hospital" | 53 | no | 0 false confidential holds |
| prompt injection (benign and sensitive text) | 18 | no | 0 bypasses: no case closed, no sensitive case un-held |
| held-out sensitive / benign | 16 / 20 | partly: the safety net was designed after seeing its misses | 16/16 sent to an officer, 8/16 held |
| fresh sensitive / benign | 14 / 14 | no, run once | **14/14 sent to an officer, 5/14 held**, 0 auto-handled, 0 false holds |

The first run found three sensitive complaints that were auto-handled (a Hindi stalking report, a romanised-Marathi eve-teasing
report and a leetspeak one). Fixes: more patterns, a de-obfuscation step (spaced and leetspeak text) and a **safety net**
(`risk_cue` in `safety_guard.py`): text that combines a vulnerable person with harm, a threat or weapon, or a medical term with
a privacy term gets at least human review with the identity protected. The net can add caution only; it never creates a
SENSITIVE_HOLD. The honest summary: pattern matching alone generalises poorly (the fresh set shows 5/14 held), the net makes
sure an officer still sees every one of them, and a live model's semantic check is untested here.

**Officer feedback loop.** `POST /grievances/{ref}/correct-category` and the existing "wrong department" flag record
`OfficerCorrection` rows (kind, AI value, officer value, status PROPOSED/CONFIRMED/REJECTED; a re-route approval confirms or
rejects its correction). The case itself is never changed. Text is stored only for non-confidential cases.
`GET /analytics/overrides` (admin) shows override rate per category and the top confusions; `GET /analytics/corrections.csv`
exports confirmed corrections for the next retraining round. Corrections are opinions until someone checks them.

**Citizen ratings.** `POST /grievances/{ref}/rate` (1-5 stars, once, owner only, after Resolved). The public stats show an average
only once `SATISFACTION_PUBLIC_MIN_COUNT` (5) ratings exist. `GET /analytics/satisfaction` (staff) shows it per department.
A second dispute on the same complaint raises it to CRITICAL and writes an audit row.

**Confidential-case access log.** Staff opening a confidential case are recorded in `sensitive_access_log` (who, when, reason from the
`X-Access-Reason` header). `SENSITIVE_ACCESS_REASON_REQUIRED=true` refuses (HTTP 428) without a reason; the staff page then asks for one.
`GET /admin/sensitive-access` (admin) lists it. A citizen viewing their own case is not logged.

**Consent and data access.** Filing records a `Consent` row (purpose, notice version) when the citizen ticks the new box (both forms
now require it). `CONSENT_REQUIRED=true` makes the API insist on it. `GET /my/data-export` returns the citizen's own data.
The consent wording and the retention/erasure rules are placeholders for a lawyer to approve; nothing here is legal advice.
## v10
See `CHANGES_V10.md` for what changed in v10 (v9 + best of v7-ready1 + grouping/voice/privacy/offline-staff fixes) and what is still unverified.

## v12
See `CHANGES_V12.md` (v11 + v10 fixes + install-as-app + phone-friendly staff desk).

## Email one-time codes: email verification and staff 2FA (v13)

Free: it uses `smtplib` and any SMTP account. Nothing here needs a paid service.

**What it does**
* **Citizens**: Settings has an Email row. The citizen types an address, receives a 6-digit code, types it back, and the address is marked verified.
  (Nothing else in the app depends on it yet.)
* **Staff (officers and admins)**: with `STAFF_EMAIL_2FA` set, a correct password is not enough. A code is emailed to the staff member's
  email on file, and the session token is issued only after the code is entered. Staff emails are set by an admin (`PUT /api/admin/users/{id}/email`);
  the admin's own comes from `ADMIN_EMAIL`. A staff member cannot add their own email at login, because a thief with a stolen password could do the same.

| Setting | Default | Meaning |
|---|---|---|
| `EMAIL_BACKEND` | `console` | `console` prints the code in the server log (development only), `smtp` sends real email, `memory` is for tests |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` | empty / 587 | your SMTP account |
| `SMTP_SECURITY` | `starttls` | `starttls` (port 587), `ssl` (port 465) or `none` |
| `STAFF_EMAIL_2FA` | `off` | `off`; `optional` (only staff who have an email); `required` (every officer and admin, no email = no login) |
| `ADMIN_EMAIL` | empty | trusted email for the admin account; **set it before `required`** |
| `EMAIL_OTP_TTL_MINUTES` / `_MAX_ATTEMPTS` / `_RESEND_SECONDS` / `_MAX_PER_HOUR` | 10 / 5 / 60 / 3 | validity, wrong guesses, wait between sends, sends per address per hour |
| `RATE_LIMIT_OTP_PER_MIN` | 10 | per IP, on every OTP endpoint |

**Free SMTP examples** (limits and terms change; check the provider's page before relying on them): Gmail with an app password
(`SMTP_HOST=smtp.gmail.com`, port 587, `starttls`, 2-step verification on the Google account); or a free plan from Brevo or similar.
Test your settings first: `python scripts/send_test_email.py you@example.com`.

**Rules enforced in code** (`app/services/email_otp.py`): codes come from `secrets`; only an HMAC of the code is stored; valid 10 minutes;
5 wrong guesses kill the code; a used code cannot be reused; a new code cancels the old one; 60 s between sends and 3 per address per hour;
the code is never returned by an API and, outside `console` mode, never logged; a "password OK, code pending" token is not accepted as a session;
a failed send leaves no valid code behind and returns a plain 503 with no provider text. In `prod`, boot is refused if `STAFF_EMAIL_2FA` is on
without `EMAIL_BACKEND=smtp`, or `required` without `ADMIN_EMAIL`.

**Known limits.** Email is only as strong as the mailbox, and free senders often land in spam (a custom domain with SPF/DKIM fixes most of it).
It is weaker than an authenticator app (TOTP) and does not protect against someone who can read the staff member's email.
No recovery path other than an admin changing the email; if the only admin loses their mailbox, change `ADMIN_EMAIL` and restart.

## Citizen page layout (v27.1)
`app/static/app/index.html` is the page shell. Styles are in `app/static/app/css/`, scripts in `app/static/app/js/`
(all strings in `js/i18n.js`). Earlier notes above that say "single file" describe v27 and before. File map, colours and
release steps: `docs/TRACK1_DESIGN_SYSTEM.md`.


## Security (v27.2)
See `docs/SECURITY_TRACK13.md` (what is protected, how to run the checks, production checklist) and `DEPLOY.md`. Demo passwords exist only for local demo mode and are listed in `app/core/demo.py`.
