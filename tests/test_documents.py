"""Tests for the document checklist (Member 4)."""
import pytest

from claim_assistant.documents import DocumentChecker


@pytest.fixture(scope="module")
def checker():
    return DocumentChecker()


def test_reimbursement_base_list(checker):
    req = checker.required("reimbursement", "APPENDECTOMY")
    assert req == ["claim_form", "photo_id", "discharge_summary", "final_bill",
                   "payment_receipts", "investigation_reports", "cancelled_cheque"]


def test_cashless_list_is_different(checker):
    req = checker.required("cashless", "APPENDECTOMY")
    assert "preauth_form" in req and "cancelled_cheque" not in req


def test_treatment_and_accident_extras(checker):
    assert "lens_invoice" in checker.required("reimbursement", "CATARACT")
    assert "prescriptions" in checker.required("reimbursement", "OPD_CONSULT")
    fracture = checker.required("reimbursement", "FRACTURE", accident=True)
    assert fracture.count("fir_or_mlc") == 1  # no duplicate when two rules ask for it


def test_missing_documents_are_flagged(checker):
    s = checker.check("reimbursement", "FRACTURE", accident=True,
                      have=["discharge_summary", "final_bill", "photo_id"])
    assert not s.complete
    assert "fir_or_mlc" in s.missing and "claim_form" in s.missing
    assert s.received == ["photo_id", "discharge_summary", "final_bill"]
    assert s.clause_id == "GEN-6.2"


def test_has_all_documents(checker):
    s = checker.check("cashless", "DENGUE", has_all=True)
    assert s.complete and s.missing == []


def test_documents_not_mentioned_count_as_missing(checker):
    assert checker.check("cashless", "DENGUE").missing == checker.required("cashless", "DENGUE")


def test_unknown_claim_type(checker):
    with pytest.raises(ValueError):
        checker.required("barter")


def test_readable_names(checker):
    assert checker.name("fir_or_mlc").startswith("FIR")
