"""Mock back-end services for the health insurance claim assistant.

Owner: Member 4 (data + mock services).

These classes stand in for the insurer's real systems. They read synthetic
JSON data from the data/ folder and write submitted claims to a local JSON
file, so every action the assistant reports can be checked on disk.

Two lookups and one write action are provided:
    PolicyService.get_policy(policy_number)   -> lookup
    ClaimService.get_claim(claim_id)          -> lookup
    ClaimService.submit_claim(payload)        -> write (simulated action)
"""
from __future__ import annotations

import copy
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_STORE = DATA_DIR / "runtime" / "claims.json"

POLICY_NUMBER_RE = re.compile(r"^HIP-\d{4}-\d{6}$")


# ---------------------------------------------------------------- errors
class ServiceError(Exception):
    """Base class for every mock-service failure."""


class ServiceUnavailableError(ServiceError):
    """The back-end could not be reached (simulated outage)."""


class RecordNotFoundError(ServiceError):
    """No record matches the identifier that was supplied."""


class InvalidRequestError(ServiceError):
    """The request is missing fields or has badly formatted values."""


# ---------------------------------------------------------------- helpers
def load_json(name: str) -> Any:
    """Load one of the synthetic data files from data/."""
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _failure_mode(explicit: str | None) -> str:
    """Failure injection for demos/tests: 'none', 'lookup' or 'submit'."""
    return (explicit or os.getenv("MOCK_FAILURE_MODE", "none")).strip().lower()


# ---------------------------------------------------------------- policy lookup
class PolicyService:
    """Read-only lookup of synthetic policies."""

    def __init__(self, failure_mode: str | None = None):
        self._policies = {p["policy_number"]: p for p in load_json("policies.json")}
        self.failure_mode = _failure_mode(failure_mode)

    def get_policy(self, policy_number: str) -> dict:
        policy_number = policy_number.strip().upper()
        if not POLICY_NUMBER_RE.match(policy_number):
            raise InvalidRequestError(
                f"'{policy_number}' is not a valid policy number (expected HIP-YYYY-NNNNNN)."
            )
        if self.failure_mode == "lookup":
            raise ServiceUnavailableError("Policy service is not responding.")
        policy = self._policies.get(policy_number)
        if policy is None:
            raise RecordNotFoundError(f"No policy found with number {policy_number}.")
        if policy.get("_simulate") == "lookup_error":
            raise ServiceUnavailableError("Policy service timed out for this record.")
        # Return a copy so callers can never change the "database" by accident.
        return copy.deepcopy(policy)


# ---------------------------------------------------------------- claim store
class ClaimService:
    """Registers claims in a JSON file and lets the user look them up."""

    REQUIRED_FIELDS = (
        "policy_number", "member_id", "treatment_code", "admission_date",
        "claim_type", "claimed_amount", "coverage_decision",
    )

    def __init__(self, store_path: str | Path | None = None, failure_mode: str | None = None):
        self.store_path = Path(store_path or os.getenv("CLAIM_STORE_PATH", DEFAULT_STORE))
        self.failure_mode = _failure_mode(failure_mode)

    # -- storage
    def _read(self) -> list[dict]:
        if not self.store_path.exists():
            return []
        with open(self.store_path, encoding="utf-8") as f:
            return json.load(f)

    def _write(self, claims: list[dict]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(claims, f, indent=2)
        tmp.replace(self.store_path)  # atomic swap: no half-written file

    # -- write action
    def submit_claim(self, payload: dict) -> dict:
        missing = [k for k in self.REQUIRED_FIELDS if payload.get(k) in (None, "")]
        if missing:
            raise InvalidRequestError(f"Claim is missing: {', '.join(missing)}")
        if self.failure_mode == "submit":
            raise ServiceUnavailableError("Claim registration service is down. Nothing was saved.")

        claims = self._read()
        year = datetime.now().year
        claim_id = f"CLM-{year}-{len(claims) + 1:06d}"
        record = {
            "claim_id": claim_id,
            "status": "REGISTERED",
            "registered_at": datetime.now().isoformat(timespec="seconds"),
            **payload,
        }
        claims.append(record)
        self._write(claims)
        return copy.deepcopy(record)

    # -- lookup
    def get_claim(self, claim_id: str) -> dict:
        claim_id = claim_id.strip().upper()
        if self.failure_mode == "lookup":
            raise ServiceUnavailableError("Claim service is not responding.")
        for c in self._read():
            if c["claim_id"] == claim_id:
                return copy.deepcopy(c)
        raise RecordNotFoundError(f"No claim found with ID {claim_id}.")
