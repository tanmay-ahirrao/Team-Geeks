"""Officer search evaluation:  python -m eval.search_eval dev | heldout
Seeds a throwaway SQLite database (text encrypted as in production), searches as admin, reports misses and wrong
results. No AI service is used."""
import json
import os
import pathlib
import sys
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/search.db"

from app.db import models as m                       # noqa: E402
from app.db.session import SessionLocal, engine      # noqa: E402
from app.services import case_query                  # noqa: E402

DATA = pathlib.Path(__file__).parent / "search"


def read(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


def seed(db):
    keys, made = {}, set()
    for c in read("cases.jsonl"):
        cat = c["category_id"]
        if cat not in made:
            made.add(cat)
            db.add(m.Category(category_id=cat, category=cat, subcategory=cat, responsible_department_id="D001", default_assignee="x",
                              sensitive=cat in ("C017", "C030"), identity_hiding=False))
        ref = "GRV-EVAL-" + c["key"].upper().replace("_", "-")
        db.add(m.Grievance(reference_no=ref, citizen_id="x", raw_text=c["text"], locality=c["locality"],
                           taluka="Nanded", category_id=cat, department_id="D001", status="TRIAGED"))
        keys[ref] = c["key"]
    db.commit()
    return keys


def main(split):
    m.Base.metadata.create_all(engine)
    db = SessionLocal()
    keys = seed(db)
    admin = m.User(username="eval", role="ADMIN", department_id=None)
    ref_of = {g.id: keys[g.reference_no] for g in db.query(m.Grievance)}
    queries = read(f"queries_{split}.jsonl")
    want_n = got_n = hit_n = perfect = 0
    for row in queries:
        result = case_query.search(db, admin, case_query.Filters(q=row["query"]))
        got = {ref_of[h.id]: h for h in result.hits}
        want = set(row["expected"])
        missed, wrong = sorted(want - set(got)), sorted(set(got) - want)
        want_n, got_n, hit_n = want_n + len(want), got_n + len(got), hit_n + len(want & set(got))
        perfect += not missed and not wrong
        if missed or wrong:
            print(f"{row['query']!r}")
            if missed:
                print("    missed:", ", ".join(missed))
            if wrong:
                print("    wrong: ", ", ".join(f"{k} ({got[k].match}: {got[k].reason})" for k in wrong))
    print(f"\n[{split}] {len(queries)} queries, {perfect} with no miss and no wrong result")
    print(f"found {hit_n}/{want_n} expected cases (missed {want_n - hit_n}); "
          f"wrong results {got_n - hit_n} of {got_n} returned")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dev")
