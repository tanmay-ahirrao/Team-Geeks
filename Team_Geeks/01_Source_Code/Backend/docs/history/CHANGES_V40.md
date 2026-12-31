# v40 = v39 + the light, needed parts of v32 (which v39 did not contain)

Added: A (no sensitive text to AI), B (auto-answer for information requests, mock webhook, SLA supervisor email),
water routing and public-trace privacy from C, and the admin button fix (missing in v39).
v39's own AI calls (duplicate suggestions, field translation) now follow the same sensitive-text rule.

Left out on purpose: local embeddings / ChromaDB (heavy). No new migration. No new package.
New features stay off until set in .env.

Not tested: Docker, a browser, a phone, live Sarvam or Langfuse, full suite on PostgreSQL.
