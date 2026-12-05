"""Document checklist: which documents a claim needs, and which are missing.

Owner: Member 4 (data, services, documents, interface).

The required list is built from data/document_rules.json in four layers:
    1. claim type   (cashless / reimbursement)
    2. care type    (e.g. out-patient needs prescriptions)
    3. treatment    (e.g. cataract needs the lens invoice)
    4. accident     (FIR or medico-legal certificate)
Because the list depends on claim type, treatment and accident, the
dialogue manager must re-run this check whenever any of those change.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from claim_assistant.services import load_json


@dataclass
class DocumentStatus:
    required: list[str]
    received: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    clause_id: str = "GEN-6.2"

    @property
    def complete(self) -> bool:
        return not self.missing


class DocumentChecker:
    def __init__(self):
        rules = load_json("document_rules.json")
        self.rules = rules
        self.catalogue = rules["documents"]
        self.treatments = {t["code"]: t for t in load_json("treatments.json")}

    def name(self, code: str) -> str:
        return self.catalogue[code]["name"]

    def required(self, claim_type: str, treatment_code: str | None = None, accident: bool = False) -> list[str]:
        if claim_type not in self.rules["by_claim_type"]:
            raise ValueError(f"Unknown claim type: {claim_type}")
        docs = list(self.rules["by_claim_type"][claim_type])
        if treatment_code:
            care = self.treatments[treatment_code]["care_type"]
            docs += self.rules["by_care_type"].get(care, [])
            docs += self.rules["by_treatment"].get(treatment_code, [])
        if accident:
            docs += self.rules["accident_extra"]
        return list(dict.fromkeys(docs))  # keep order, drop duplicates

    def check(self, claim_type: str, treatment_code: str | None = None, accident: bool = False,
              have: list[str] | None = None, has_all: bool = False) -> DocumentStatus:
        """Compare what the user said they have against the required list.

        Anything required that the user has not confirmed is treated as missing:
        the assistant never assumes a document was provided.
        """
        req = self.required(claim_type, treatment_code, accident)
        have_set = set(req) if has_all else set(have or [])
        received = [d for d in req if d in have_set]
        missing = [d for d in req if d not in have_set]
        return DocumentStatus(req, received, missing, self.rules["clause_id"])
