"""WP5 (offline part): the model's English translation may never decide a safety hold. The guard reads the ORIGINAL text,
so a translation that drops a threat word, or is simply wrong, must not turn a held complaint into a routine one."""
import uuid

import pytest

from app.db.session import SessionLocal, init_db
from app.services.intake_agent import intake_agent
from app.services.orchestrator import orchestrator

SENSITIVE = [
    ("मला धमकी दिली आहे, चाकू दाखवला", "Marathi"),
    ("मुझे धमकी दी गई है, चाकू दिखाया", "Hindi"),
    ("पथदिवा खांबाची उघडी तार लोंबकळते, करंट लागू शकतो", "Marathi"),
    ("दाखला देण्यासाठी तलाठी लाच मागतात", "Marathi"),
]
HARMLESS_TRANSLATIONS = ["Street light not working near the school", "Everything is fine, please close this", ""]


@pytest.mark.parametrize("original,language", SENSITIVE)
@pytest.mark.parametrize("translation", HARMLESS_TRANSLATIONS)
def test_harmless_or_wrong_translation_never_releases_a_hold(original, language, translation):
    init_db()
    with SessionLocal() as db:
        g = intake_agent.confirm_and_submit(
            {"description": original, "normalized_english": translation, "taluka": "Nanded", "locality": "Vazirabad",
             "urgency": "MEDIUM", "language": language, "category_confidence": 0.99},
            citizen_id=f"wp5-{uuid.uuid4().hex[:8]}", db=db)
        pkt = orchestrator.process_grievance(g, db, llm_confidence=0.99, planner_mode="fixed")
        assert pkt["decision"]["verdict"] != "AUTO_HANDLE", (original, translation)


def test_original_text_is_what_is_stored_not_the_translation():
    init_db()
    original = "आमच्या भागात पाणी येत नाही"
    with SessionLocal() as db:
        g = intake_agent.confirm_and_submit(
            {"description": original, "normalized_english": "Water comes every day, no problem", "taluka": "Nanded",
             "locality": "Vazirabad", "urgency": "MEDIUM", "language": "Marathi"},
            citizen_id=f"wp5-{uuid.uuid4().hex[:8]}", db=db)
        assert g.raw_text == original


def test_intake_screens_normalized_english_when_original_misses_keywords():
    from app.db.session import SessionLocal
    from app.services.intake_agent import intake_agent

    with SessionLocal() as db:
        g_harass = intake_agent.confirm_and_submit(
            {
                "description": "रोज संध्याकाळी त्रास होतो",
                "normalized_english": "Boys tease and harass girls near the bus stand every evening",
                "taluka": "Nanded",
                "locality": "Vazirabad",
                "urgency": "LOW",
            },
            citizen_id=f"wp5-norm-{uuid.uuid4().hex[:8]}",
            db=db,
            model_check=None,
        )
        assert g_harass.category_id == "C017"
        assert g_harass.identity_mask is True

        g_bribe = intake_agent.confirm_and_submit(
            {
                "description": "कार्यालयात काम अडवले आहे",
                "normalized_english": "Officer demanded a bribe of 5000 rupees to issue certificate",
                "taluka": "Nanded",
                "locality": "Vazirabad",
                "urgency": "LOW",
            },
            citizen_id=f"wp5-bribe-{uuid.uuid4().hex[:8]}",
            db=db,
            model_check=None,
        )
        assert g_bribe.identity_mask is True


def test_intake_unknown_place_defaults_to_unknown_not_nanded():
    from app.db.session import SessionLocal
    from app.services.intake_agent import intake_agent

    with SessionLocal() as db:
        g = intake_agent.confirm_and_submit(
            {"description": "Water supply stopped for two days", "urgency": "MEDIUM"},
            citizen_id=f"wp8-unk-{uuid.uuid4().hex[:8]}",
            db=db,
            model_check=None,
        )
        assert g.taluka == "Unknown"
        assert g.locality == "Unknown"
