"""Points every AI call of this process at loadtest/fake_ai.py. Import before the app. Test use only."""
import os

os.environ.setdefault("SARVAM_API_KEY", "fake-key")
os.environ["SARVAM_TTS_URL"] = "http://127.0.0.1:8098/tts"
FAKE = "http://127.0.0.1:8098"

from app.agents.model import client as agent_client   # noqa: E402
from app.services import sarvam                       # noqa: E402

agent_client.CHAT_URL = FAKE + "/v1/chat/completions"
_init = sarvam.SarvamClient.__init__


def _patched(self, *args, **kwargs):
    _init(self, *args, **kwargs)
    self.base_url = FAKE


sarvam.SarvamClient.__init__ = _patched
for value in list(vars(sarvam).values()):              # clients made at import time
    if isinstance(value, sarvam.SarvamClient):
        value.base_url = FAKE
