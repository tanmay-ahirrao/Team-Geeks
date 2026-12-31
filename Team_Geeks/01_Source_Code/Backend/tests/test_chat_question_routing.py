"""A complaint phrased as a question must reach the filing chat; only process questions go to help search."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path("app/static/app/js/similar.js").read_text(encoding="utf-8")
RULE = SOURCE.split("// help-intent:start", 1)[1].split("\n", 1)[1].split("// help-intent:end", 1)[0]

COMPLAINTS = [
    "Why has nobody collected the garbage for a week?",
    "Can someone fix the streetlight near my house?",
    "Water has not come for 3 days, what should we do?",
    "How long will this drain stay blocked?",
    "Who will repair the pothole on Station Road?",
    "Garbage is piling up. Which department handles it?",
    "वजिराबादमध्ये तीन दिवसांपासून पाणी का येत नाही?",
    "आमच्या गल्लीतील दिवे कधी दुरुस्त होणार?",
    "रस्त्यावर कचरा पडला आहे, कोणी उचलणार का?",
    "हमारे इलाके में तीन दिन से पानी क्यों नहीं आ रहा?",
    "सड़क का गड्ढा कब ठीक होगा?",
    "क्या कोई हमारी गली की नाली साफ़ करेगा?",
    "paani kab aayega?",
    "kachra ka uchalla nahi?",
]
HELP = [
    "Which department handles water leakage?",
    "Who is responsible for streetlights?",
    "How do I file a complaint about potholes?",
    "Where can I report illegal dumping?",
    "How long does it take to fix a streetlight?",
    "What documents are needed for a land record correction?",
    "पाणी गळतीसाठी कोणता विभाग आहे?",
    "तक्रार कशी करावी?",
    "कचऱ्याची तक्रार कुठे करायची?",
    "दुरुस्तीला किती दिवस लागतात?",
    "पानी की समस्या के लिए कौन सा विभाग है?",
    "शिकायत कैसे करें?",
    "स्ट्रीटलाइट की शिकायत कहाँ करें？",
    "इसमें कितने दिन लगेंगे?",
    "pani ke liye kaunsa vibhag hai?",
    "takrar kuthe karaychi?",
]


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_only_process_questions_go_to_help_search():
    cases = COMPLAINTS + HELP + ["Which department handles water"]      # the last one has no question mark
    script = RULE + f"\nprocess.stdout.write(JSON.stringify({json.dumps(cases)}.map(isQ)))"
    out = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    got = dict(zip(cases, json.loads(out)))
    assert [c for c in COMPLAINTS if got[c]] == []
    assert [c for c in HELP if not got[c]] == []
    assert got[cases[-1]] is False
