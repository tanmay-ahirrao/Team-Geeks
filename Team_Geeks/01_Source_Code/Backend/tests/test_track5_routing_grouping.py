"""PRD Track 5: paraphrased water and street light complaints route and group (end to end, offline)."""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.db.models import Grievance, IncidentMember
from app.db.session import SessionLocal
from app.main import app
from tests.sync_helper import process_submitted

LIST8_WATER = "Water has not come in Shivaji Nagar Nanded since 3 days"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _file(client, text, locality):
    r = client.post("/api/auth/register", json={"username": f"t5_{uuid.uuid4().hex[:8]}", "password": "Passw0rd!x", "full_name": "T"})
    assert r.status_code == 200, r.text
    r = client.post("/api/grievances/submit", headers={"Authorization": f"Bearer {r.json()['access_token']}"},
                    data={"description": text, "taluka": "Nanded", "locality": locality, "consent": "true"})
    assert r.status_code == 200, r.text
    process_submitted(r.json())
    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == r.json()["reference_no"]).one()
        return g.category_id, g.confidence, g.status, g.incident_token, g.reference_no


def _incident_ids(refs):
    with SessionLocal() as db:
        return [
            (m.incident_id if (m := db.query(IncidentMember).filter(IncidentMember.grievance_id == ref).first()) else None)
            for ref in refs
        ]


def test_list8_water_routes_and_groups(client):
    first, second = (_file(client, LIST8_WATER, "Shivaji Nagar") for _ in range(2))
    assert first[0] == second[0] == "C004"
    assert first[3] != second[3]
    incs = _incident_ids([first[4], second[4]])
    assert incs[0] is not None and incs[0] == incs[1]


@pytest.mark.parametrize("locality,category,texts", [
    ("Purvapeth", "C004", [
        "No water supply in our lane for the last four days",
        "Our taps have been dry since Monday, please restore the water",
        "तीन दिन से हमारे इलाके में पानी नहीं आ रहा है",
        "आमच्या भागात चार दिवसांपासून नळाला पाणी आलेले नाही",
        "pani nahi aa raha hai do din se hamare mohalle me",
    ]),
    ("Uttarwadi", "C009", [
        "आमच्या गल्लीतील पथदिवा बंद आहे",
        "शिवाजी नगर मधील स्ट्रीट लाईट बंद आहे",
        "रस्त्यावरील दिवे बंद आहेत",
        "रस्त्यावरचे लाईट बंद आहेत, कृपया दुरुस्त करा",
        "आमच्या चौकातला रस्त्यावरचा दिवा आठवडाभर पेटत नाही",
        "हमारी गली के खंभे की बत्ती कई दिनों से नहीं जल रही",
        "The lamp post on our street has been dark for a week",
        "aamchya gallit street light band aahe 5 divsanpasun",
    ]),
])
def test_rewordings_route_confidently_and_group(client, locality, category, texts):
    results = [_file(client, t, locality) for t in texts]
    for text, (cat, conf, _status, _token, _ref) in zip(texts, results):
        assert cat == category and conf >= 0.62, (text, cat, conf)
    assert len({r[3] for r in results}) == len(texts), [r[3] for r in results]
    incs = _incident_ids([r[4] for r in results])
    assert len(set(incs)) == 1 and incs[0] is not None, incs


@pytest.mark.parametrize("text", ["आमच्या घरातील लाईट बंद आहे", "हमारे घर की लाइट बंद है"])
def test_power_cut_at_home_is_still_held_for_an_officer(client, text):
    _cat, conf, status, _token, _inc = _file(client, text, "Dakshinpura")
    assert conf < 0.62 and status == "TRIAGED"


@pytest.mark.parametrize("text", [
    "सड़क की बत्तियाँ हफ्ते भर से बंद हैं", "सड़क की लाइट तीन दिन से खराब है", "हमारी सड़क की बत्ती रात में नहीं जलती",
])
def test_road_lights_are_street_lights_not_road_damage(client, text):
    assert _file(client, text, "Paschimpura")[0] == "C009"


def test_damaged_road_stays_a_road_complaint(client):
    assert _file(client, "सड़क टूटी हुई है और सड़क की बत्ती भी बंद है", "Madhyapura")[0] == "C001"


def test_reworded_water_cut_reports_group(client):
    texts = ["No water supply in our lane for the last four days", "Water supply has stopped in our colony since yesterday",
             "Our water supply has been cut off for two days", "Water has stopped coming to our building"]
    results = [_file(client, t, "Navinwadi") for t in texts]
    assert {r[0] for r in results} == {"C004"}
    assert len({r[3] for r in results}) == len(texts)
    incs = _incident_ids([r[4] for r in results])
    assert len(set(incs)) == 1 and incs[0] is not None


@pytest.mark.parametrize("text", [
    "सड़क की लाइट का तार नीचे गिरा है", "स्ट्रीट लाइट का तार टूट गया है", "स्ट्रीट लाईटची तार तुटून खाली पडली आहे",
    "पथदिव्याच्या तारा लोंबकळत आहेत", "The street light wire has fallen on the road",
    "A wire from the lamp post is hanging low", "street light ka tar niche gira hai",
])
def test_fallen_street_light_wire_is_held(client, text):
    cat, _conf, status, _token, _inc = _file(client, text, "Taarwadi")
    assert cat == "C010" and status == "SENSITIVE_HOLD"
