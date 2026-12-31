# Installation

Requires Python 3.12.

```bash
cd 01_Source_Code/Backend
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
cp .env.example .env           # then add the flags from Environment_Configuration.md
python -m scripts.prestart
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
python -m app.worker           # second terminal
```

Citizen app: http://localhost:8000 · Staff: /staff · API docs: /docs

## Checks

```bash
python -m pytest tests -q
python scripts/demo_all_extensions.py
```
