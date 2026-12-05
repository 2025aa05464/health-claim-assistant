
"""Dialogue state: what the assistant knows so far, across turns.

Owner: Sheetal Prakash Baranwal (Student ID 2025AA05353) (dialogue state + dialogue manager).

The state holds:
  * goal      - what the user is trying to do (file_claim, check_coverage, ...)
  * slots     - the details collected so far (policy number, patient, dates, ...)
  * derived   - results computed from slots (policy record, coverage, documents)
  * expected  - the slot the assistant asked for last (gives context to the NLU)
  * history   - the conversation, for transcripts and debugging

Corrections: DEPENDENCIES says which derived results depend on which slot.
When a slot changes, set_slot() clears everything that depended on it and
cancels any pending confirmation, so the dialogue manager re-checks and
asks the user to confirm again. This is how "re-check anything that
depended on it" from the brief is implemented.

SessionStore saves each state as JSON so a conversation can continue after
a restart (and the API can serve several users at once).
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from claim_assistant.services import DATA_DIR

# Which details each goal needs, in the order the assistant asks for them.
# Some are conditional; the dialogue manager decides when to skip them.
REQUIRED_SLOTS = {
    "file_claim": ["policy_number", "member_id", "treatment", "admission_date", "discharge_date",
                   "accident", "claim_type", "claimed_amount", "documents"],
    "check_coverage": ["policy_number", "member_id", "treatment", "admission_date", "accident"],
    "check_documents": ["treatment", "claim_type", "accident"],
    "claim_status": ["claim_id"],
}

# slot -> derived results that must be recomputed when the slot changes
# ("documents" slot = list of document codes the user said they have;
#  "doc_status" = derived required/missing check)
DEPENDENCIES = {
    "policy_number": ["policy", "coverage"],
    "member_id": ["coverage"],
    "treatment": ["coverage", "doc_status"],
    "admission_date": ["coverage"],
    "discharge_date": ["coverage"],
    "accident": ["coverage", "doc_status"],
    "claim_type": ["coverage", "doc_status"],
    "claimed_amount": ["coverage"],
    "documents": ["doc_status"],
}
DATE_SLOTS = ("admission_date", "discharge_date")


@dataclass
class DialogueState:
    session_id: str = "default"
    goal: str | None = None
    slots: dict = field(default_factory=dict)
    derived: dict = field(default_factory=dict)     # policy, coverage, doc_status
    expected: str | None = None                      # slot we last asked for
    awaiting_confirmation: bool = False
    last_date_slot: str = "admission_date"           # target of "make it Friday instead"
    failed_attempts: dict = field(default_factory=dict)
    claim_id: str | None = None
    history: list = field(default_factory=list)

    # ---------- slots
    def set_slot(self, name: str, value) -> tuple | None:
        """Set a slot. Returns (name, old, new) if an existing value was changed."""
        old = self.slots.get(name)
        if old == value:
            return None
        self.slots[name] = value
        if name in DATE_SLOTS:
            self.last_date_slot = name
        # invalidate everything that depended on this slot
        for key in DEPENDENCIES.get(name, []):
            self.derived.pop(key, None)
        if name == "policy_number":         # new policy -> the patient must be re-identified
            self.slots.pop("member_id", None)
        self.awaiting_confirmation = False   # any change needs a fresh confirmation
        self.failed_attempts.pop(name, None)
        return (name, old, value) if old is not None else None

    def has(self, name: str) -> bool:
        return self.slots.get(name) is not None

    def fail(self, name: str) -> int:
        self.failed_attempts[name] = self.failed_attempts.get(name, 0) + 1
        return self.failed_attempts[name]

    def reset(self) -> None:
        sid, hist = self.session_id, self.history
        self.__init__(session_id=sid)
        self.history = hist

    def add_turn(self, role: str, text: str) -> None:
        self.history.append({"role": role, "text": text})

    # ---------- persistence (dates <-> ISO strings)
    def to_dict(self) -> dict:
        d = asdict(self)
        d["slots"] = {k: v.isoformat() if isinstance(v, date) else v for k, v in self.slots.items()}
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "DialogueState":
        s = cls(**d)
        for k in DATE_SLOTS:
            if isinstance(s.slots.get(k), str):
                s.slots[k] = date.fromisoformat(s.slots[k])
        return s


class SessionStore:
    """One JSON file per session under data/runtime/sessions/."""

    def __init__(self, folder: str | Path | None = None):
        self.folder = Path(folder or os.getenv("SESSION_DIR", DATA_DIR / "runtime" / "sessions"))
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        safe = "".join(c for c in session_id if c.isalnum() or c in "-_") or "default"
        return self.folder / f"{safe}.json"

    def load(self, session_id: str) -> DialogueState:
        p = self._path(session_id)
        if p.exists():
            return DialogueState.from_dict(json.loads(p.read_text(encoding="utf-8")))
        return DialogueState(session_id=session_id)

    def save(self, state: DialogueState) -> None:
        self._path(state.session_id).write_text(
            json.dumps(state.to_dict(), indent=2, default=str), encoding="utf-8")

    def delete(self, session_id: str) -> None:
        self._path(session_id).unlink(missing_ok=True)
