"""Old case memory against the evidence retriever on messy queries. Run: python -m eval.rag.run_eval

With RAG_EMBED_URL and RAG_EMBED_KEY set, this sends only these test queries and the mock history to the provider."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from app.core.config import settings
from app.db.session import SessionLocal, init_db
from app.nlp.retrieval import retrieval_engine
from app.rag.retriever import HybridRetriever
from app.rag.embedder import from_settings

LANGS = ("English", "Hindi", "Marathi", "Hinglish")


def load():
    good, off = [], []
    for line in (Path(__file__).with_name("queries.psv")).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        cat, *texts = line.split("|")
        if cat == "-":
            off += texts
        else:
            good += [(lang, t, cat) for lang, t in zip(LANGS, texts)]
    return good, off


def score(search, good, off):
    """search(query) -> list of category ids, best first."""
    table = defaultdict(lambda: [0, 0, 0, 0])            # top1, top5, nothing returned, total
    for lang, q, cat in good:
        got = search(q)
        for key in (lang, "ALL"):
            row = table[key]
            row[0] += got[:1] == [cat]
            row[1] += cat in got[:5]
            row[2] += not got
            row[3] += 1
    return table, sum(not search(q) for q in off), len(off)


def report(name, result):
    table, rejected, n_off = result
    print(f"\n{name}\n  {'language':9} {'top-1':>7} {'top-5':>7} {'no result':>10}")
    for key in (*LANGS, "ALL"):
        t1, t5, empty, n = table[key]
        print(f"  {key:9} {t1:>3}/{n:<3} {t5:>3}/{n:<3} {empty:>6}/{n}")
    print(f"  off-topic correctly returned nothing: {rejected}/{n_off}")


def main():
    init_db()
    db = SessionLocal()
    good, off = load()
    report("Current case memory", score(
        lambda q: [h["category_id"] for h in retrieval_engine.search(q, db, top_k=5)["neighbors"]], good, off))
    new = HybridRetriever(from_settings())

    def search(q):
        return [h["category_id"] for h in new.search(db, q, top_k=5)["hits"]]
    mode = new.search(db, "water")["mode"]
    report(f"Evidence retriever ({mode})", score(search, good, off))
    if mode == "dense+keyword":
        chosen = settings.RAG_MIN_DENSE
        print("\nThreshold sweep (RAG_MIN_DENSE):")
        for value in (0.40, 0.45, 0.50, 0.55, 0.60):
            settings.RAG_MIN_DENSE = value
            table, rejected, n_off = score(search, good, off)
            print(f"  {value:.2f}  top-5 {table['ALL'][1]}/{table['ALL'][3]}  off-topic rejected {rejected}/{n_off}")
        settings.RAG_MIN_DENSE = chosen
    else:
        print("\nDense search did not run: set RAG_EMBED_URL and RAG_EMBED_KEY to measure it.")


if __name__ == "__main__":
    main()
