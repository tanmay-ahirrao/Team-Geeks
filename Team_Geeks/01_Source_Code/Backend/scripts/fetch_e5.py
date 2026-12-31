"""Download multilingual-e5-small (MIT) as int8 ONNX, about 135 MB, once. Run: python scripts/fetch_e5.py"""
import sys
import urllib.request
from pathlib import Path

REV = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"      # pinned, so everyone gets the same files
BASE = f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{REV}/"
FILES = {"onnx/model_quantized.onnx": "model_quantized.onnx", "tokenizer.json": "tokenizer.json"}

out = Path(__file__).resolve().parent.parent / "data" / "models" / "e5-small"
out.mkdir(parents=True, exist_ok=True)
for remote, name in FILES.items():
    target = out / name
    if target.exists():
        print(f"already there: {name}")
        continue
    print(f"downloading {name} ...", flush=True)
    part = out / (name + ".part")
    try:
        urllib.request.urlretrieve(BASE + remote, part)      # fails on a short download
    except Exception as e:
        sys.exit(f"download failed ({e}). Check the internet connection and run this again.")
    part.replace(target)
    print(f"saved {name}: {target.stat().st_size / 1e6:.0f} MB")
print(f"done: {out}")
