# Environment configuration

Copy `Backend/.env.example` to `Backend/.env`. Never commit `.env`.

## Turn on all 7 extensions

```
POLICY_VERSIONS_ENABLED=true
POLICY_APPLY_ENABLED=true
POLICY_FIELDS_ENABLED=true
TASKS_AS_SOURCE_OF_TRUTH=true
MULTI_CATEGORY_ENABLED=true
TASK_ROUTING_ENABLED=true
PHOTO_EVIDENCE_ENABLED=true
SILENT_CITIZEN_ENABLED=true
RECURRING_HOTSPOTS_ENABLED=true
ESCALATION_LEVELS_ENABLED=true
```

Extension 2 needs no flag.

## Local demo

`DEMO_MODE=true` (local only).

## Optional credentials

| Variable | Used for |
|---|---|
| SARVAM_API_KEY | voice, translation, AI intake |
| LANGFUSE_PUBLIC_KEY / SECRET_KEY | tracing |
| SMTP_PASSWORD | email codes |
| DATA_ENCRYPTION_KEY | encryption of stored data |
| ADMIN_PASSWORD | first admin account |
