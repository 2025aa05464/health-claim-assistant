"""Policy-clause retrieval with BM25."""

from __future__ import annotations

import math
import re
from collections import Counter

from claim_assistant.services import load_json


STOPWORDS = set("""
a an the is are was were be been of to in on for and or with by at as it its this that
what which how when who whom do does did can could will would should my our your i me we you any
there their them than then from into per after before about under up over not no if so such
""".split())


def stem(word: str) -> str:
    """Very small suffix stripper."""
    for suf in (
        "isation", "ization", "ations", "ation",
        "ings", "ing", "ed", "es", "s"
    ):
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            return word[:-len(suf)]

    return word


def analyze(text: str) -> list[str]:
    words = re.findall(
        r"[a-z0-9]+",
        text.lower().replace("-", " ")
    )

    return [
        stem(w) for w in words
        if w not in STOPWORDS
    ]


class ClauseRetriever:
    def __init__(
        self,
        clauses: list[dict] | None = None,
        k1: float = 1.5,
        b: float = 0.75
    ):
        self.clauses = (
            clauses if clauses is not None
            else load_json("policy_clauses.json")
        )

        self.by_id = {
            c["clause_id"]: c for c in self.clauses
        }

        self.k1, self.b = k1, b

        self.docs = [
            analyze(
                f"{c['title']} {c['text']} "
                f"{' '.join(c['tags'])} "
                f"{' '.join(c['tags'])}"
            )
            for c in self.clauses
        ]

        self.tf = [Counter(d) for d in self.docs]

        self.avg_len = (
            sum(len(d) for d in self.docs) / len(self.docs)
        )

        df = Counter(
            t for d in self.docs for t in set(d)
        )

        n = len(self.docs)

        self.idf = {
            t: math.log(
                1 + (n - df_t + 0.5) / (df_t + 0.5)
            )
            for t, df_t in df.items()
        }

    def _score(self, i: int, q_terms: list[str]) -> float:
        tf, dl = self.tf[i], len(self.docs[i])
        s = 0.0

        for t in q_terms:
            if t in tf:
                f = tf[t]

                s += (
                    self.idf[t] * f * (self.k1 + 1)
                    / (
                        f + self.k1 * (
                            1 - self.b
                            + self.b * dl / self.avg_len
                        )
                    )
                )

        return s

    def search(
        self,
        query: str,
        plan: str | None = None,
        k: int = 3,
        min_score: float = 1.0
    ) -> list[tuple[dict, float]]:

        q = analyze(query)

        if not q:
            return []

        results = []

        for i, clause in enumerate(self.clauses):

            if plan and plan not in clause["plans"]:
                continue

            score = self._score(i, q)

            if score >= min_score:
                results.append((clause, round(score, 3)))

        results.sort(
            key=lambda r: r[1],
            reverse=True
        )

        return results[:k]

    def get(self, clause_id: str) -> dict:
        return self.by_id[clause_id]

def cite(clause: dict) -> str:
    """Format a policy clause citation."""

    return (
        f"[{clause['clause_id']}] "
        f"{clause['title']}: "
        f"{clause['text']}"
    )