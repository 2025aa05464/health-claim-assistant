"""Tests for the mock back-end services (Member 4)."""
import pytest

from claim_assistant.services import (
    ClaimService, InvalidRequestError, PolicyService,
    RecordNotFoundError, ServiceUnavailableError,
)


def test_policy_lookup_returns_record():
    policy = PolicyService(failure_mode="none").get_policy("hip-2024-100001")
    assert policy["holder"] == "Asha Verma"
    assert policy["plan"] == "SILVER"


def test_policy_lookup_unknown_number():
    with pytest.raises(RecordNotFoundError):
        PolicyService(failure_mode="none").get_policy("HIP-2024-123456")


def test_policy_lookup_bad_format():
    with pytest.raises(InvalidRequestError):
        PolicyService(failure_mode="none").get_policy("12345")


def test_policy_lookup_simulated_outage():
    with pytest.raises(ServiceUnavailableError):
        PolicyService(failure_mode="none").get_policy("HIP-2024-999999")


def test_returned_policy_is_a_copy():
    svc = PolicyService(failure_mode="none")
    svc.get_policy("HIP-2024-100001")["holder"] = "changed"
    assert svc.get_policy("HIP-2024-100001")["holder"] == "Asha Verma"


def _payload():
    return {
        "policy_number": "HIP-2024-100001", "member_id": "M1",
        "treatment_code": "APPENDECTOMY", "admission_date": "2026-11-20",
        "claim_type": "reimbursement", "claimed_amount": 85000,
        "coverage_decision": "COVERED",
    }


def test_submit_and_lookup_claim(tmp_path):
    svc = ClaimService(store_path=tmp_path / "claims.json", failure_mode="none")
    record = svc.submit_claim(_payload())
    assert record["claim_id"].startswith("CLM-")
    assert svc.get_claim(record["claim_id"])["status"] == "REGISTERED"


def test_submit_failure_saves_nothing(tmp_path):
    store = tmp_path / "claims.json"
    with pytest.raises(ServiceUnavailableError):
        ClaimService(store_path=store, failure_mode="submit").submit_claim(_payload())
    assert not store.exists()


def test_submit_rejects_incomplete_payload(tmp_path):
    svc = ClaimService(store_path=tmp_path / "claims.json", failure_mode="none")
    with pytest.raises(InvalidRequestError):
        svc.submit_claim({"policy_number": "HIP-2024-100001"})
