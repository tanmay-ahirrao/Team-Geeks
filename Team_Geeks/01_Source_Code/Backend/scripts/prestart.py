"""Run ONCE before the web workers start (Alembic migrations + CSV seed + accounts).
Avoids several workers seeding the same tables at the same moment."""
from pathlib import Path
from alembic import command
from alembic.config import Config
from app.agents.loader import import_models
from app.core.security import validate_runtime_config
from app.db.session import init_db


def run_migrations() -> None:
    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(cfg, "head")


if __name__ == "__main__":
    validate_runtime_config()
    run_migrations()
    from app.agents.loader import import_models
    import_models()
    init_db()
    print("Database ready.")
