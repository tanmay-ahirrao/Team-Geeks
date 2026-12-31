"""Pure-logic tests (no web framework / database needed)."""
import time
import pytest
from app.services import similar_core as sc
from app.services import translation as tr

SECRET = "k" * 40

def test_handle_roundtrip_and_user_binding():
    h = sc.make_handle(SECRET, 5, "GRV-2026-0001", 0.71)
    assert sc.read_handle(SECRET, h, 5) == {"ref": "GRV-2026-0001", "score": 0.71}
    assert sc.read_handle(SECRET, h, 6) is None            # another account cannot replay it
    assert sc.read_handle("x" * 40, h, 5) is None          # forged / wrong key
    assert sc.read_handle(SECRET, "garbage", 5) is None
    assert "GRV-2026-0001" not in h.split(".")[0]          # header carries nothing; payload is signed (opaque to the UI)

def test_handle_with_other_token_type_is_rejected():
    import jwt
    t = jwt.encode({"sub": "5", "g": "GRV-1", "u": 5}, SECRET, algorithm="HS256")
    assert sc.read_handle(SECRET, t, 5) is None

@pytest.mark.parametrize("m,txt", [(10, "under 100 m"), (340, "about 300 m"), (1600, "about 1.5 km"), (None, None)])
def test_distance_is_rounded_never_exact(m, txt):
    assert sc.distance_band(m) == txt

def test_gps_only_nudges_it_does_not_create_matches():
    assert sc.adjust_with_distance(0.30, 10) < 0.52        # close but unrelated text stays below threshold
    assert sc.adjust_with_distance(0.60, 5000) < 0.52      # far apart pushes a borderline match out
    assert sc.adjust_with_distance(0.60, None) == 0.60

def test_rank_threshold_order_and_limit():
    c = [{"score": .9, "dist_m": 400}, {"score": .9, "dist_m": 20}, {"score": .51}, {"score": .6}, {"score": .55}, {"score": .53}]
    out = sc.rank(c, .52)
    assert [x["score"] for x in out] == [.9, .9, .6] and out[0]["dist_m"] == 20 and len(out) == sc.MAX_SUGGESTIONS

def test_distance_round():
    assert sc.distance_round(None) is None and sc.distance_round(12) == 100 and sc.distance_round(340) == 300 and sc.distance_round(1620) == 1500

@pytest.mark.parametrize("k,ok", [("abcdefgh", True), ("a" * 64, True), ("short", False), ("a b c d e f g", False), ("a" * 65, False), (None, False)])
def test_idempotency_key_format(k, ok):
    assert (sc.valid_idempotency_key(k) is not None) == ok

# ---- translation helpers ----
def test_protect_restore_keeps_facts():
    t = "Pothole near GRV-2026-1234 since 12/03/2026, call 9876543210, 3 days"
    m, o = tr.protect(t)
    assert "GRV-2026-1234" not in m and "9876543210" not in m
    out, ok = tr.restore(m, o)
    assert out == t and ok

def test_dropped_placeholder_is_flagged():
    m, o = tr.protect("Road 5 km long")
    out, ok = tr.restore("सड़क लंबी", o)
    assert ok is False

def test_cache_key_depends_on_everything():
    base = tr.cache_key("a", "en", "hi", "m1")
    assert base != tr.cache_key("a", "en", "mr", "m1") and base != tr.cache_key("a", "en", "hi", "m2") and base != tr.cache_key("b", "en", "hi", "m1")

class _FakeClient:
    is_configured = True
    chat_model = "fake"
    last_ai_mode = "live"
    def __init__(self, fn): self.fn, self.calls = fn, 0
    def chat_completion(self, messages, temperature=0, max_tokens=0):
        self.calls += 1
        return self.fn(messages[-1]["content"])

def test_service_translates_caches_and_never_mutates_source():
    svc = tr.TranslationService()
    c = _FakeClient(lambda t: "रस्त्यावर खड्डा " + t[t.index("\u27e6"):] if "\u27e6" in t else "रस्त्यावर खड्डा")
    src = "Pothole on road GRV-2026-0009"
    a = svc.translate(src, "en", "mr", client=c)
    b = svc.translate(src, "en", "mr", client=c)
    assert "GRV-2026-0009" in a["translated"] and a["verified"] and not a["cached"]
    assert b["cached"] and c.calls == 1
    assert src == "Pothole on road GRV-2026-0009"

def test_unverified_result_is_not_cached():
    svc = tr.TranslationService()
    c = _FakeClient(lambda t: "खड्डा")                   # drops the placeholder
    r = svc.translate("Pothole 25 cm deep", "en", "hi", client=c)
    assert r["verified"] is False
    svc.translate("Pothole 25 cm deep", "en", "hi", client=c)
    assert c.calls == 2

def test_same_language_and_errors():
    svc = tr.TranslationService()
    assert svc.translate("hello", "en", "en", client=_FakeClient(lambda t: ""))["same_language"]
    for args in (("", "en", "hi"), ("x" * 2001, "en", "hi"), ("hi", "en", "fr"), ("hi", "xx", "hi")):
        with pytest.raises(tr.TranslationError) as e:
            svc.translate(*args, client=_FakeClient(lambda t: "x"))
        assert e.value.status == 422

def test_not_configured_and_provider_failure_are_errors_not_fake_output():
    svc = tr.TranslationService()
    nc = _FakeClient(lambda t: "x"); nc.is_configured = False
    with pytest.raises(tr.TranslationError) as e:
        svc.translate("hello", "en", "hi", client=nc)
    assert e.value.status == 503
    fb = _FakeClient(lambda t: "mock"); fb.last_ai_mode = "fallback"
    with pytest.raises(tr.TranslationError):
        svc.translate("hello there", "en", "hi", client=fb)


# ---- enhancement guard ----
from app.services import enhance as en

@pytest.mark.parametrize("orig,new,ok", [
    ("pothole on road near school many bike fall", "There is a pothole on the road near the school; many bikes have fallen.", True),
    ("pothole near school", "There is a 30 cm deep pothole near the school.", False),                  # invented number
    ("pothole near school", "pothole near school", False),                                              # unchanged
    ("pothole near school", "", False),
    ("pothole near school", "Pothole near school, see www.example.com", False),                          # invented link
    ("road is bad", "The road is in a very bad condition " * 20, False),                                 # inflated
    ("रस्त्यावर १० खड्डे आहेत", "रस्त्यावर 10 खड्डे आहेत.", True),                                         # same number, Devanagari digits
    ("रस्त्यावर १० खड्डे आहेत", "रस्त्यावर 12 खड्डे आहेत.", False),
])
def test_enhancement_never_adds_facts(orig, new, ok):
    assert en.check_enhanced(orig, new)[0] == ok

def test_enhance_service_paths():
    class C:
        is_configured = True; last_ai_mode = "live"
        def __init__(s, out): s.out = out
        def chat_completion(s, m, temperature=0, max_tokens=0): return s.out
    assert en.enhance("pothole near school many bike fall", "en", C("A pothole near the school has made many bikes fall."))["enhanced"]
    assert en.enhance("pothole near school", "en", C("A 40 cm pothole near the school."))["enhanced"] is None
    nc = C("x"); nc.is_configured = False
    with pytest.raises(en.EnhanceError) as e:
        en.enhance("pothole near school", "en", nc)
    assert e.value.status == 503
    with pytest.raises(en.EnhanceError):
        en.enhance("pothole near school", "fr", C("x"))


# ---- civic knowledge assistant (answers come only from the data files) ----
import csv
from pathlib import Path
from app.services import knowledge as kn

_D = Path(__file__).resolve().parent.parent / "data"
_CATS = list(csv.DictReader(open(_D / "grievance_category_master.csv", encoding="utf-8-sig")))
_DEPS = list(csv.DictReader(open(_D / "department_directory.csv", encoding="utf-8-sig")))

@pytest.mark.parametrize("q,dept", [
    ("Which department handles water leakage?", "Water Supply Department"),
    ("How do I report a damaged road?", "Public Works Department"),
    ("who fixes street light not working", "Electricity Distribution Department"),
    ("garbage not collected", "Sanitation Department"),
])
def test_knowledge_names_the_right_department(q, dept):
    r = kn.answer(q, _CATS, _DEPS)
    assert r["matched"] and r["items"][0]["department"] == dept

@pytest.mark.parametrize("q", ["what is the weather tomorrow", "How to apply for a passport?", "hospital doctor absent", ""])
def test_knowledge_says_not_sure_instead_of_guessing(q):
    assert kn.answer(q, _CATS, _DEPS) == {"matched": False, "items": []}
