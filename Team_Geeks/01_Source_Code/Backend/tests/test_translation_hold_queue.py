from app.db.session import SessionLocal, init_db
from app.services.intake_agent import intake_agent


def test_translation_only_hold_keeps_status_and_category_on_queue_path():
    init_db()
    with SessionLocal() as db:
        from app.db.models import User
        u = User(username="tr_hold_user", password_hash="x", full_name="C", role="CITIZEN", is_active=True)
        db.add(u); db.commit()
        g = intake_agent.confirm_and_submit(
            {"description": "xyz", "normalized_english": "A live electric wire has fallen on the road"},
            u.id, db, defer_classification=True)
        assert g.status == "SENSITIVE_HOLD" and g.category_id and g.identity_mask is not None
        db.rollback()
