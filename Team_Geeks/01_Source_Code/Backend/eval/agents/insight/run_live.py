"""Score tool and filter choice with a REAL model. Not run by the authors.

  python eval/agents/insight/run_live.py app.some.module:factory
factory() must return a contracts.ModelClient. Target: at least 27/30 exact.
"""
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.agents.contracts import Budget  # noqa: E402
from app.agents.insight import planner  # noqa: E402

HERE = Path(__file__).parent


class _Ctx:
    class trace:
        span = staticmethod(lambda *a: None)

    def __init__(self, model):
        self.model, self.budget = model, Budget()


def main(target):
    module, name = target.split(":")
    model = getattr(importlib.import_module(module), name)()
    vocabulary = json.loads((HERE / "vocabulary.json").read_text(encoding="utf-8"))
    cases = [json.loads(x) for x in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()]
    right = 0
    for c in cases:
        steps = planner.plan(_Ctx(model), c["question"], vocabulary)
        ok = steps == [(c["tool"], c["args"])]
        right += ok
        if not ok:
            print(c["id"], "expected", c["tool"], c["args"], "got", steps)
    print(f"exact: {right}/{len(cases)} (author-written set)")


if __name__ == "__main__":
    main(sys.argv[1])
