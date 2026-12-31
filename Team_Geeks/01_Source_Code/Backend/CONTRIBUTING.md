# Contributing

## Set up

Python 3.12.

```bash
pip install -r requirements.txt -c constraints.txt
cp .env.example .env
python -m scripts.prestart
```

See `RUN_LOCAL.md` to run the app.

## Before you send a change

- Run `python -m pytest tests -q`. Say which tests already failed before your change.
- If you changed JavaScript, run `node --check` on the file.
- Keep the change small. Do not mix refactoring with a fix.

## Rules

- **The model proposes, code decides.** Safety rules, the policy gate and auto-resolution stay deterministic.
- Sensitive cases must never be auto-handled or shown publicly.
- Citizen-facing text is needed in Marathi, Hindi and English.
- Do not edit generated information pages by hand. Edit `scripts/track8_content.py`, then run
  `python scripts/track8_build_pages.py` (see `docs/track8/README.md`).
- Do not commit `.env`, keys or real personal data. CI scans for secrets.
- Do not present figures from synthetic or developer-written data as real-world accuracy.
