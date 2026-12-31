"""An officer correction on a Marathi complaint helps Hindi and English versions. Fake translations, no network."""
import uuid
import pytest

from app.db.models import Grievance, OfficerCorrection
from app.db.session import SessionLocal, init_db
from app.services import learned_routes
from app.services.normalizer import normalize_to_english

MR = ["आमच्या गल्लीत पाण्याच्या पाईपमधून पाणी गळत आहे", "गल्लीतील पाईप फुटून पाणी वाहत आहे", "आमच्या घराजवळ पाईपलाईनमधून पाणी गळती होत आहे"]
HI = "हमारी गली में पानी के पाइप से पानी लीक हो रहा है"
EN = "Water is leaking from the water pipe in our lane"
NO_WATER_HI = "तीन दिन से हमारे घर में पानी नहीं आ रहा है"
NO_WATER_EN = "There is no water supply in our house for three days"
FAKE = dict(zip(MR + [HI, NO_WATER_HI], [
    "Water is leaking from the water pipe in our lane", "The pipe in the lane has burst and water is leaking",
    "Water is leaking from the pipeline near our house", "Water is leaking from the water pipe in our street",
    "There has been no water supply in our house for three days"]))


def stored(raw):                       # what the worker saves after a successful translation
    return normalize_to_english(FAKE[raw])


def _wipe(db):
    for model in (OfficerCorrection, Grievance):
        db.query(model).filter(model.reference_no.like("XL-%")).delete(synchronize_session=False)
    db.commit()
    learned_routes.reset_cache()


@pytest.fixture
def db():
    init_db()
    with SessionLocal() as s:
        _wipe(s)
        yield s
        _wipe(s)


def teach(db, translated=True):
    for i, raw in enumerate(MR):
        ref, norm = f"XL-{uuid.uuid4().hex[:8]}", stored(raw) if translated else normalize_to_english(raw)
        db.add(Grievance(reference_no=ref, citizen_id="citizen_0", raw_text=raw, normalized_text=norm))
        db.add(OfficerCorrection(reference_no=ref, kind="CATEGORY", original_value="C028", corrected_value="C006",
                                 officer=f"OFFICER:{'ab'[i % 2]}", status="CONFIRMED", text_snapshot=norm))
    db.commit()


@pytest.mark.parametrize("text,english", [(HI, stored(HI)), (EN, None), (EN, EN)])
def test_marathi_corrections_help_hindi_and_english(db, text, english):
    teach(db)
    m = learned_routes.match(db, text, english)
    assert m and m.category_id == "C006" and m.state == "TRUSTED", m


@pytest.mark.parametrize("text,english", [(NO_WATER_HI, stored(NO_WATER_HI)), (NO_WATER_EN, None),
                                          ("No water is coming from the pipe in our lane", None),
                                          ("Dirty water is coming from the water pipe in our lane", None)])
def test_no_water_is_not_a_water_leak(db, text, english):
    teach(db)
    assert learned_routes.match(db, text, english) is None


def test_a_changed_translation_refreshes_the_cache(db):
    teach(db, translated=False)
    assert learned_routes.match(db, EN) is None
    for g in db.query(Grievance).filter(Grievance.reference_no.like("XL-%")):
        g.normalized_text = stored(g.raw_text)
    db.commit()                        # no reset_cache()
    assert learned_routes.match(db, EN) is not None
