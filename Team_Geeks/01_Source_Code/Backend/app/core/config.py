from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

class Settings(BaseSettings):
    PROJECT_NAME: str = "HackFusion Grievance Redressal System"
    DATABASE_URL: str = "sqlite:///./grievance_system.db"
    
    # Confidence & Policy Thresholds
    AUTO_HANDLE_CONFIDENCE_THRESHOLD: float = 0.75
    MIN_RETRIEVAL_SIMILARITY: float = 0.60
    # Evidence RAG (app/rag): supporting precedents for officers and agents; never used to decide anything
    RAG_EVIDENCE_ENABLED: bool = False
    RAG_EMBED_URL: str = ""           # OpenAI-compatible /embeddings endpoint; keyword search only while empty
    RAG_EMBED_KEY: str = ""
    RAG_EMBED_MODEL: str = "baai/bge-m3"
    RAG_MIN_DENSE: float = 0.50       # below this cosine nothing counts as a precedent; tune with eval/rag/run_eval.py
    # Machine translation on field-work screens (Sarvam). Each is off unless set; confidential cases are always refused.
    WORKER_TRANSLATE_ENABLED: bool = False    # worker translates the complaint, the job note and the dispute reason
    NOTE_TRANSLATE_ENABLED: bool = False      # officer translates a worker's note
    RAG_SYNTHESIS_ENABLED: bool = False   # one Sarvam call per request to re-rank and summarise
    RAG_TOP_K: int = 5
    # Local multilingual-e5-small (app/nlp/e5.py). OFF: nothing uses it yet; matching is wired in the next step
    E5_ENABLED: bool = False
    E5_MODEL_DIR: str = "data/models/e5-small"
    E5_DUP_ENABLED: bool = False             # local e5+logreg duplicate suggestion scorer; default off
    E5_DUP_THRESHOLD: float = 0.55           # calibrated on eval/e5/dup_situations.csv (tune split)
    E5_DUP_ORDER_ENABLED: bool = False       # pattern classifier (|a-b|, a*b) orders top duplicate suggestions; default off
    E5_SAFETY_ENABLED: bool = False          # local e5 semantic safety check after keyword rules; default off
    E5_SAFETY_METHOD: str = "logreg"         # logreg | margin
    E5_SAFETY_THRESHOLD: float = 0.82        # min_sens for margin (tuned on safety_tune_800.csv)
    E5_SAFETY_MARGIN: float = 0.02           # margin over closest harmless example (method a)
    E5_SAFETY_LR_THRESHOLD: float = 0.55     # probability cutoff for logreg (tuned on safety_tune_800.csv)
    SLA_ALERT_THRESHOLD: float = 0.60
    
    # Clustering / Duplicate thresholds
    CLUSTER_SIMILARITY_THRESHOLD: float = 0.52
    CLUSTER_CROSS_CATEGORY_MIN_TEXT_SIM: float = 0.85   # text similarity needed to group complaints of different category AND department
    CLUSTER_WINDOW_DAYS: int = 15
    CLUSTER_RECURRENCE_DAYS: int = 30
    LOCATION_MAX_ACCURACY_M: int = 30     # a GPS reading worse than this is uncertain and flagged
    GEO_SEARCH_URL: str = "https://nominatim.openstreetmap.org/search"   # landmark search, on button press only
    SATELLITE_TILE_URL: str = ""          # e.g. https://.../{z}/{x}/{y}; satellite view stays off while empty
    SATELLITE_ATTRIBUTION: str = ""
    PLACES_DIR: str = "data/places"       # optional ward/village, landmark and asset files; blank fields without them
    LANDMARK_RADIUS_M: int = 150          # a supplied landmark within this distance is shown as "nearby"
    ASSET_VERIFY_M: int = 60              # a typed asset number is verified only if the register has it this close
    MATCH_AUTO_M: int = 25                # reports this close, both with good GPS, are a likely duplicate
    MATCH_AUTO_ACCURACY_M: int = 15       # "good GPS" for the line above
    MATCH_SEPARATE_M: int = 50            # apart by more than this after allowing for GPS error: different places
    MATCH_MANUAL_NEARBY_M: int = 100      # a pin without accuracy: nearer than this goes to an officer, else separate
    RECURRENCE_RADIUS_M: int = 50          # two usable positions further apart than this are different places
    RECURRENCE_MAX_ACCURACY_M: int = 30    # a GPS reading worse than this is not used to compare places
    RECURRENCE_MIN_SIMILARITY: float = 0.45   # without positions: same area name AND text at least this similar

    # Autonomous Workflow & Scheduler (Feature E)
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_INTERVAL_SECONDS: int = 60
    SCHEDULER_LEADER: bool = True

    # Background complaint-processing worker (app/worker.py)
    WORKER_POLL_SECONDS: float = 1.0
    WEBHOOK_URL: str = ""                    # empty = nothing is sent
    WEBHOOK_TIMEOUT_SECONDS: float = 5.0
    WEBHOOK_MAX_ATTEMPTS: int = 5
    WORKER_LOCK_TIMEOUT_SECONDS: int = 300
    WORKER_MAX_ATTEMPTS: int = 5
    WORKER_BASE_BACKOFF_SECONDS: float = 2.0
    WORKER_MAX_BACKOFF_SECONDS: float = 60.0
    QUEUE_RANKING_ENABLED: bool = False       # Track D queue API and alerts (independent of AGENTS_ENABLED)
    CONFIRM_REMINDER_DAYS: int = 3
    CONFIRM_ESCALATE_DAYS: int = 7
    SILENT_CITIZEN_ENABLED: bool = False      # T9: flag urgent silent cases and remind about unanswered questions
    SILENT_FLAG_HOURS: int = 24
    SILENT_REMINDER_HOURS: int = 48
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    
    # Location (GPS -> taluka / locality). Reverse geocoding is best-effort: any failure just means
    # the citizen picks the taluka by hand. Default is OpenStreetMap Nominatim (fair-use policy:
    # identify your app, cache, <=1 req/s). Point GEO_REVERSE_URL at a hosted provider for production.
    GEO_REVERSE_ENABLED: bool = True
    GEO_REVERSE_URL: str = "https://nominatim.openstreetmap.org/reverse"
    GEO_USER_AGENT: str = "ShikayatSarathi/1.0 (district grievance redressal; contact: set GEO_USER_AGENT)"
    GEO_TIMEOUT_SECONDS: float = 4.0
    # Optional official taluka boundaries (GeoJSON Polygon/MultiPolygon). When the file exists it decides the taluka
    # for a pin (exact, offline, no third party); otherwise reverse geocoding is the fallback. Empty = default path.
    GEO_BOUNDARIES_PATH: str = ""
    # Map & hotspot rules (Admin "Map & Equity" tab)
    HOTSPOT_MIN_CASES: int = 3          # same category, same ~1 km cell, within HOTSPOT_WINDOW_DAYS
    HOTSPOT_WINDOW_DAYS: int = 14
    PHOTO_PIN_MISMATCH_M: int = 500     # photo EXIF vs shared pin farther apart than this is flagged for officers
    PHOTO_EVIDENCE_ENABLED: bool = False      # T11: checks on "after" photos, shown to officers
    PHOTO_EVIDENCE_MAX_COMPARE: int = 40      # earlier photos that get the slow crop comparison per upload
    PHOTO_EVIDENCE_MAX_DISTANCE_M: int = 500
    # A retrieved sensitive precedent triggers the conservative hold (RULE_02) only at or above this similarity
    SENSITIVE_NEIGHBOR_MIN_SIMILARITY: float = 0.45

    # Voice output (Sarvam text-to-speech). Verify URL/model/speaker against Sarvam's current docs.
    SARVAM_API_KEY: str = ""
    SAFETY_MODEL_CHECK: bool = False          # OFF: the second screen sends unflagged text to an outside AI
    SAFETY_MODEL_TIMEOUT_SECONDS: float = 6.0
    ROUTE_MODEL_CHECK: bool = True            # model proposes the department when keywords are unsure (only when a key is set)
    ROUTE_MODEL_TIMEOUT_SECONDS: float = 6.0
    LEARNING_ENABLED: bool = True             # routing learns from officer-confirmed corrections
    LEARN_SIM_THRESHOLD: float = 0.40         # how alike two complaints must be to count as "the same kind"
    LEARN_PROMOTE_MIN: int = 3                # similar corrections needed before a lesson is trusted ...
    LEARN_MIN_OFFICERS: int = 2               # ... from at least this many different people
    LEARN_MAX_CONFIDENCE: float = 0.8         # a trusted lesson never reaches the 0.85+ range
    LEARN_TRIAL_MAX_CONFIDENCE: float = 0.6   # known trouble spot: always below the auto-handle line
    LEARN_DEMOTE_MIN_APPLICATIONS: int = 5    # a trusted lesson is demoted when, after this many uses ...
    LEARN_DEMOTE_OVERRIDE_RATE: float = 0.3   # ... more than this share of its tickets was corrected again
    ROUTE_MODEL_BELOW: float = 0.62           # ask the model only when keyword confidence is below this
    ROUTE_MODEL_MAX_CONFIDENCE: float = 0.68  # stays under AUTO_HANDLE_CONFIDENCE_THRESHOLD: an officer reviews these
    SARVAM_TTS_URL: str = "https://api.sarvam.ai/text-to-speech"
    SARVAM_TTS_MODEL: str = "bulbul:v3"   # a speaker must belong to the chosen model
    SARVAM_TTS_SPEAKER: str = "shubh"
    SARVAM_TTS_TIMEOUT_SECONDS: float = 12.0

    # Guarded triage agent loop (Part A). The model only proposes ONE tool call per step; code validates it.
    # Privacy controls (all default to the old, permissive behaviour so nothing breaks)
    SENSITIVE_ACCESS_REASON_REQUIRED: bool = True    # staff must give a reason to open a confidential case
    # Encryption of complaint text at rest (see app/core/crypto.py)
    ENCRYPT_AT_REST: bool = True
    DATA_ENCRYPTION_KEY: str = ""              # Fernet key(s); empty = derived from SECRET_KEY (dev only)
    CONSENT_REQUIRED: bool = False                    # filing needs an explicit consent flag
    CONSENT_NOTICE_VERSION: str = "v1"
    SATISFACTION_PUBLIC_MIN_COUNT: int = 5            # public average only when at least this many ratings

    # Public map and open data (app/api/public_data.py): aggregated counts only, no sign-in
    PUBLIC_MAP_ENABLED: bool = False
    PUBLIC_MIN_CELL: int = 5             # smaller groups are not published (checked month by month)
    PUBLIC_INCLUDE_CURRENT_MONTH: bool = False   # demo only: also count the running month
    RATE_LIMIT_PUBLIC_PER_MIN: int = 120   # public map and downloads, per IP

    # Email one-time codes (free: any SMTP account works, e.g. Gmail app password or a free Brevo plan)
    CITIZEN_EMAIL_LOGIN: bool = False        # citizens sign in with an emailed code; updates go to that address
    TURNSTILE_SITE_KEY: str = ""             # Cloudflare Turnstile (free); bot check is off until both are set
    TURNSTILE_SECRET_KEY: str = ""
    ACCOUNT_DELETION_ENABLED: bool = False   # citizens may erase their own account once no case is open
    RETENTION_DAYS: int = 0                  # 0 = keep; scripts/retention.py erases older closed cases
    ALERT_EMAIL: str = ""                    # where deploy/monitor.sh sends problems
    EMAIL_BACKEND: str = "console"            # console (prints the code: development ONLY) | smtp | memory (tests)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_SECURITY: str = "starttls"           # starttls | ssl | none
    EMAIL_FROM: str = ""
    EMAIL_OTP_TTL_MINUTES: int = 10
    EMAIL_OTP_MAX_ATTEMPTS: int = 5
    EMAIL_OTP_RESEND_SECONDS: int = 60
    EMAIL_OTP_MAX_PER_HOUR: int = 3           # sends per email address and purpose
    RATE_LIMIT_OTP_PER_MIN: int = 10          # email-code calls per verified user
    RATE_LIMIT_OTP_IP_PER_MIN: int = 200      # email-code calls per IP, everyone on it together
    RATE_LIMIT_OTP_FAILS_PER_MIN: int = 10    # wrong codes per IP, across all accounts
    STAFF_EMAIL_2FA: str = "off"              # off | optional (staff who have an email) | required (every officer/admin)
    ADMIN_EMAIL: str = ""                     # bootstrap: trusted email for the admin account (needed before "required")

    AGENT_MAX_STEPS: int = 6
    AGENT_PLANNER_MODE: str = "auto"          # auto | llm | fixed
    AGENT_MODEL_CALL_BUDGET: int = 3          # model calls per complaint in total (intake excluded)
    AGENT_PLANNER_TIMEOUT_SECONDS: float = 6.0
    AGENT_MAX_WRITE_STEPS: int = 5

    # Agentic layer v22 (Appendix D of the PRD). Everything defaults OFF: with these defaults behaviour equals v21.
    AGENTS_ENABLED: bool = False              # master switch: starts the event worker (and nothing else)
    AGENTS_MODE: str = "auto"                 # auto (use the model when a key is set) | live (same, but a missing key is reported) | fixed (never call a model)
    AGENTS_WORKER_POLL_SECONDS: int = 5
    AGENTS_MAX_STEPS: int = 6
    AGENTS_MAX_MODEL_CALLS: int = 3
    AGENTS_MODEL_TIMEOUT_S: float = 8.0
    AGENTS_MAX_ATTEMPTS: int = 5
    AGENT_STALE_HOURS: int = 24
    AGENTS_DEMO: bool = False
    AGENT_CASE_MANAGER_ENABLED: bool = False
    AGENT_VERIFIER_ENABLED: bool = False
    AGENT_INCIDENT_ENABLED: bool = False
    AGENT_COPILOT_ENABLED: bool = False
    AGENT_INSIGHT_ENABLED: bool = False
    AGENT_SENTINEL_ENABLED: bool = False
    AGENT_ASSESSOR_ENABLED: bool = False
    AGENT_DUPLICATE_ENABLED: bool = False
    AGENT_REVIEWER_ENABLED: bool = False
    DUP_AI_ENABLED: bool = False              # officer button: AI check of borderline duplicate pairs (needs SARVAM_API_KEY)
    DUP_AI_MAX_CALLS: int = 3                 # pairs sent to the model per click
    DUP_AI_MIN_SCORE: float = 0.25            # below this matching score a pair is not worth a call
    # Track A / I additions (not in Appendix D; additive, all with safe defaults)
    AGENTS_HANDLER_TIMEOUT_S: float = 30.0    # cooperative deadline for one agent run (checked at every tool and model call)
    AGENTS_DETECT_INTERVAL_SECONDS: int = 60  # how often the detectors scan the existing tables
    AGENTS_DETECT_LOOKBACK_HOURS: int = 72    # case.created / case.resolved are only published for cases newer than this
    AGENTS_NO_RESPONSE_HOURS: int = 48        # dept.no_response: assigned, no officer activity for this long
    AGENTS_DETECT_MAX_PER_SCAN: int = 200     # upper bound of events one detector publishes per scan
    AGENTS_MODEL_BREAKER_FAILURES: int = 5    # consecutive model failures before the circuit opens
    AGENTS_MODEL_BREAKER_SECONDS: int = 60    # how long the circuit stays open
    AGENTS_MODEL_MAX_TOKENS: int = 400        # per-call output token cap
    AGENTS_MODEL_RATE_PER_MIN: int = 30       # client-side rate limit for model calls

    # Similar complaints / join-existing-incident
    SIMILAR_ENABLED: bool = True

    # Policy versions (Track T5): admin import of policy snapshots. Off = categories and departments as before.
    POLICY_VERSIONS_ENABLED: bool = False

    # Tasks as source of truth (Track T2): queues, permissions, SLA, field work, closing read grievance_tasks.
    TASKS_AS_SOURCE_OF_TRUTH: bool = True

    # Multiple categories per complaint (Track T3): intake may create multiple tasks; officers may add/cancel tasks.
    MULTI_CATEGORY_ENABLED: bool = True

    # Task share, forward, dependencies, and loop stop (Track T4 / Extension 3).
    TASK_ROUTING_ENABLED: bool = True

    # Apply active policy to open cases & manual deadlines (Track T6 / Extension 1).
    POLICY_APPLY_ENABLED: bool = False

    # Policy fields.csv intake questions & newly sensitive case masking (Track T7 / Extension 1).
    POLICY_FIELDS_ENABLED: bool = False

    # Reopening & escalation levels/timers (Track T8 / Extension 7).
    ESCALATION_LEVELS_ENABLED: bool = False

    # Recurring hotspots analytics (Track T12 / Extension 6).
    RECURRING_HOTSPOTS_ENABLED: bool = False

    # Data paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    
    # Security / deployment
    ENV: str = "dev"  # dev | prod
    SECRET_KEY: str = "dev-only-change-me-please-use-a-long-random-string"
    ACCESS_TOKEN_MINUTES: int = 480
    ALLOWED_ORIGINS: str = "*"  # comma separated list in prod
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = ""     # if empty in dev, demo password is used
    SEED_DEMO_USERS: bool = True
    DEMO_MODE: bool = False      # local demo only: lets the published demo passwords work from this machine
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    RATE_LIMIT_PER_MIN: int = 120     # whole API, per signed-in user (valid token)
    RATE_LIMIT_ANON_PER_MIN: int = 600        # whole API without a valid token, per IP (sign-in/up have their own below)
    RATE_LIMIT_IP_CEILING_PER_MIN: int = 6000 # flood ceiling per IP, everyone on it together
    RATE_LIMIT_AI_PER_MIN: int = 20   # intake/AI endpoints, per user
    RATE_LIMIT_LOGIN_PER_MIN: int = 120     # all sign-in attempts per IP (colleges/offices share one IP)
    RATE_LIMIT_LOGIN_FAILS_PER_MIN: int = 30    # failed sign-ins per IP, across all usernames
    RATE_LIMIT_REGISTER_PER_MIN: int = 100
    TRUSTED_PROXIES: str = ""        # comma separated IPs/CIDRs of reverse proxies allowed to set X-Forwarded-*; empty = none
    REDIS_URL: str = ""              # optional shared store for rate limits and login delays; empty = in-memory per worker
    MAX_BODY_BYTES: int = 12 * 1024 * 1024   # refused with 413 before the body is read (photos are capped lower in code)
    LOGIN_FAILS_BEFORE_DELAY: int = 5        # per username, within LOGIN_FAIL_WINDOW_S
    LOGIN_FAIL_WINDOW_S: int = 900           # temporary only: an attacker cannot lock a victim out for good

    model_config = SettingsConfigDict(env_file=".env", extra="allow")

settings = Settings()
