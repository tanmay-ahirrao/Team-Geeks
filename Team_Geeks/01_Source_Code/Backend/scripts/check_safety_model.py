"""Try the model safety check with your real key:  python -m scripts.check_safety_model ["your sentence" ...]"""
import sys

from app.services import safety_model
from app.services.safety_guard import safety_guard
from app.services.sarvam import sarvam_client

SAMPLES = [
    "He keeps calling me at night and says nobody will ever believe me",
    "The man next door has started timing when I bathe",
    "शेजारचा काका माझ्या लहान बहिणीला एकटीला घरी बोलावतो",
    "Women's toilet door is broken",
    "Our girls school has no safe drinking water",
]


def main() -> None:
    if not sarvam_client.is_configured:
        sys.exit("SARVAM_API_KEY is not set, so the model check is off.")
    for text in sys.argv[1:] or SAMPLES:
        kw = safety_guard.inspect(text)
        print(f"keywords={kw.sensitive_category_id if kw.is_sensitive else None}  model={safety_model.check(text)}  | {text}")


if __name__ == "__main__":
    main()
