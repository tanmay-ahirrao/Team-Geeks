import os
import sqlite3
import subprocess
import sys
from pathlib import Path


def test_prestart_creates_the_agent_tables(tmp_path):
    """Web processes must find every table already there, or they race to create them."""
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'fresh.db'}"}
    subprocess.run([sys.executable, "-m", "scripts.prestart"], cwd=Path(__file__).resolve().parents[1], env=env,
                   check=True, capture_output=True, timeout=120)
    with sqlite3.connect(tmp_path / "fresh.db") as db:
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"ag_events", "ag_assessments", "ag_cm_state", "ag_duplicate_pairs", "ag_questions", "ag_reviews",
            "ag_verify_results"} <= names
