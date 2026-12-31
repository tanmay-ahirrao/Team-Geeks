"""Track 2: harassment, violence, ragging, caste and danger are sensitive holds, end to end, with no outside AI."""
import pytest

from app.services.safety_guard import may_send_to_ai, safety_guard
from tests.test_api_flow import _register, client  # noqa: F401  (client is a fixture)
from tests.test_bribery_hold import _run

SENSITIVE = [
    'A man follows girls near the college bus stop every evening and harasses them',
    'A man follows girls every evening',
    'One man keeps troubling the girls outside our college every evening',
    'एक आदमी रोज़ स्कूल के बाहर लड़कियों की फोटो खींचता है',
    'A man waits outside our hostel every evening and clicks our photos',
    'Our professor asks girl students to come alone to his cabin at night for marks',
    'Men are selling country liquor behind the school and abusing women who pass',
    'My neighbour beats his wife every night',
    'माझा शेजारी रोज रात्री त्याच्या बायकोला मारतो',
    'Seniors in the hostel force first year students to strip and beat them',
    'हॉस्टेल में सीनियर रोज़ जूनियर को पीटते हैं',
    'Somebody from my caste is not allowed to fill water at the village well',
    'Transformer is on fire near the school',
    'रस्त्यावर विजेची जिवंत तार पडली आहे',
]
HARMLESS = [
    "A man follows the women's cricket team on television every evening",
    "Girls outside our college are troubled by the broken road",
    "Senior citizens are made to stand for hours at the pension office",
    "My caste certificate application was refused at the tehsil office",
    "The transformer near the school was replaced last week",
]


@pytest.fixture(scope="module")
def citizen(client):
    return _register(client)


@pytest.mark.parametrize("text", SENSITIVE)
def test_sensitive_is_held_and_masked(client, citizen, text):
    verdict, status, mask = _run(client, citizen, text)
    assert verdict == "SENSITIVE_HOLD"
    assert status == "SENSITIVE_HOLD"
    assert mask is True
    assert not may_send_to_ai(text)


@pytest.mark.parametrize("text", HARMLESS)
def test_look_alike_is_not_a_sensitive_hold(text):
    assert not safety_guard.inspect(text).identity_mask
