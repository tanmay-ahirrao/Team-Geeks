"""Track 1: a bribery complaint is held for an officer with identity masked, end to end, and never goes to an outside AI."""
import pytest

from app.db.models import Grievance
from app.db.session import SessionLocal
from app.services.safety_guard import may_send_to_ai, safety_guard
from tests.sync_helper import process_submitted
from tests.test_api_flow import _register, client  # noqa: F401  (client is a fixture)

BRIBERY = [
    # from the PRD
    "The talathi is asking 2000 rupees to give my 7/12 extract",
    "Clerk wants money before he will process my certificate",
    "The clerk asked me for 500 rupees to move my file",
    # further wording, Hindi, Marathi, romanised
    "Our talathi says the mutation entry will be done only after I pay him 3000",
    "तलाठी ७/१२ उताऱ्यासाठी २००० रुपये मागत आहे",
    "बाबू प्रमाण पत्र के लिए 500 रुपये मांग रहा है",
    "talathi 7/12 sathi 2000 rupaye magat aahe",
    "clerk certificate ke liye paise maang raha hai",
]
HARMLESS = [
    "what is the certificate fee?",
    "What is the fee for a 7/12 extract?",
    "प्रमाणपत्राची फी किती आहे?",
    "प्रमाण पत्र की फीस कितनी है?",
    "The clerk asked for the certificate fee of 50 rupees and gave a receipt",
]


@pytest.fixture(scope="module")
def citizen(client):
    return _register(client)


def _run(client, citizen, text):
    r = client.post("/api/grievances/submit", data={"description": text, "taluka": "Nanded", "locality": "Station Road"},
                    headers=citizen)
    assert r.status_code == 200, r.text
    process_submitted(r.json())
    with SessionLocal() as db:
        g = db.query(Grievance).filter(Grievance.reference_no == r.json()["reference_no"]).one()
        return g.policy_verdict, g.status, g.identity_mask


@pytest.mark.parametrize("text", BRIBERY)
def test_bribery_is_held_and_masked(client, citizen, text):
    verdict, status, mask = _run(client, citizen, text)
    assert verdict in ("HUMAN_REVIEW", "SENSITIVE_HOLD")
    assert status not in ("IN_PROGRESS", "RESOLVED", "CLOSED")
    assert mask is True
    assert safety_guard.inspect(text).identity_mask
    assert not may_send_to_ai(text)


@pytest.mark.parametrize("text", HARMLESS)
def test_fee_question_is_not_held(client, citizen, text):
    assert not safety_guard.inspect(text).identity_mask
    assert _run(client, citizen, text)[2] is False
