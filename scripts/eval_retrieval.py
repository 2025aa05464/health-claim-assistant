"""Retrieval quality on data/retrieval_eval.json:
hit@1, hit@3 and MRR.

Run: python scripts/eval_retrieval.py
"""

import json
import sys
from pathlib import Path


sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent)
)

from claim_assistant.retrieval import ClauseRetriever  # noqa: E402


retriever = ClauseRetriever()

cases = json.loads(
    Path("data/retrieval_eval.json").read_text()
)

hit1 = hit3 = 0
rr_sum = 0.0
misses = []

for case in cases:

    ranked = [
        c["clause_id"]
        for c, _ in retriever.search(
            case["query"],
            case["plan"],
            k=10,
            min_score=0.0
        )
    ]

    rank = (
        ranked.index(case["relevant"]) + 1
        if case["relevant"] in ranked
        else None
    )

    hit1 += rank == 1
    hit3 += rank is not None and rank <= 3
    rr_sum += 1 / rank if rank else 0

    if rank != 1:
        misses.append((
            case["query"],
            case["plan"],
            case["relevant"],
            ranked[:3]
        ))

n = len(cases)

print(f"Queries: {n}")
print(f"hit@1 : {hit1}/{n} = {hit1 / n:.1%}")
print(f"hit@3 : {hit3}/{n} = {hit3 / n:.1%}")
print(f"MRR   : {rr_sum / n:.3f}")

if misses:
    print("\nNot ranked first:")

    for q, plan, rel, top in misses:
        print(
            f"  {q!r} [{plan}] "
            f"expected {rel}, top-3 {top}"
        )