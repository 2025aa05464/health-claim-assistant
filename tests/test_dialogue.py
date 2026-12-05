"""End-to-end conversation tests for the dialogue manager (Sheetal Prakash Baranwal - Student ID 2025AA05353).

Each test drives a full conversation through DialogueManager.handle() with a
fixed date and a temporary claim store, then checks the replies AND the real
effect (the claim written to the mock store).
"""
from datetime import date

import pytest

from claim_assistant.dialogue import DialogueManager
from claim_assistant.services import ClaimService, PolicyService
from claim_assistant.state import DialogueState

TODAY = date(2026, 12, 5)


@pytest.fixture
def make(tmp_path):
    def _make(failure_mode="none"):
        claims = ClaimService(store_path=tmp_path / "claims.json", failure_mode=failure_mode)
        return DialogueManager(PolicyService(failure_mode="none"), claims, today=TODAY), DialogueState("t")
    return _make


def chat(dm, state, *messages):
    return [dm.handle(state, m) for m in messages]


def test_happy_path_registers_claim(make):
    dm, s = make()
    replies = chat(dm, s, "I want to file a claim for my appendix surgery", "HIP-2024-100001",
                   "admitted on 20 Nov", "discharged on 23 Nov", "reimbursement", "85000", "all", "yes")
    assert "Shall I register this claim?" in replies[-2]
    assert "Claim ID: CLM-" in replies[-1]
    stored = dm.claims.get_claim(s.claim_id)          # the claim really exists
    assert stored["claimed_amount"] == 85000 and stored["coverage_decision"] == "COVERED"


def test_several_details_in_one_message(make):
    dm, s = make()
    r = dm.handle(s, "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                     "discharged 23 Nov, reimbursement, total 85000")
    assert "Which of these do you have?" in r      # jumped straight to the last question
    assert s.slots["claimed_amount"] == 85000


def test_family_policy_asks_who_the_patient_is(make):
    dm, s = make()
    r = dm.handle(s, "file a claim, policy HIP-2025-100002")
    assert "Who was the patient?" in r
    r = dm.handle(s, "my daughter")
    assert "no insured daughter" in r
    dm.handle(s, "Kabir")
    assert s.slots["member_id"] == "M3"


def test_correction_rechecks_coverage(make):
    dm, s = make()
    r = chat(dm, s, "claim for my wife's cataract surgery, policy HIP-2025-100002", "admitted on 3 Nov")
    assert "NOT COVERED" in r[-1] and "[GEN-2.2]" in r[-1]
    r = dm.handle(s, "sorry, it was dengue not cataract")
    assert "Updated the treatment" in r and "COVERED" in r and "NOT COVERED" not in r


def test_make_it_friday_instead(make):
    dm, s = make()
    chat(dm, s, "claim for knee replacement, policy HIP-2024-100001", "admitted on Monday")
    r = dm.handle(s, "make it Friday instead")
    assert "Updated the admission date from 30 Nov 2026 to 04 Dec 2026" in r


def test_change_after_summary_needs_new_confirmation(make):
    dm, s = make()
    chat(dm, s, "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                "discharged 23 Nov, reimbursement, total 85000", "all")
    assert s.awaiting_confirmation
    r = dm.handle(s, "change the amount to 90000")
    assert "Updated the claimed amount" in r and "Shall I register this claim?" in r
    dm.handle(s, "yes")
    assert dm.claims.get_claim(s.claim_id)["claimed_amount"] == 90000


def test_missing_documents_flagged(make):
    dm, s = make()
    chat(dm, s, "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                "discharged 23 Nov, reimbursement, total 85000")
    r = dm.handle(s, "I have the discharge summary and final bill but not the reports")
    assert "Missing documents" in r and "Investigation / lab reports" in r


def test_unknown_and_invalid_policy(make):
    dm, s = make()
    dm.handle(s, "file a claim")
    assert "doesn't look like a valid policy number" in dm.handle(s, "my policy number is 12345")
    assert "couldn't find a policy" in dm.handle(s, "HIP-2024-123456")


def test_policy_service_outage(make):
    dm, s = make()
    r = dm.handle(s, "file a claim, policy HIP-2024-999999")
    assert "isn't responding" in r and "policy_number" not in s.slots


def test_submit_failure_is_reported_and_can_be_retried(make, tmp_path):
    dm, s = make(failure_mode="submit")
    chat(dm, s, "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                "discharged 23 Nov, reimbursement, total 85000", "all")
    r = dm.handle(s, "yes")
    assert "NOT submitted" in r and s.claim_id is None
    assert not (tmp_path / "claims.json").exists()   # nothing was written
    dm.claims.failure_mode = "none"
    assert "Claim ID:" in dm.handle(s, "yes")


def test_lapsed_policy_blocks_claim(make):
    dm, s = make()
    r = chat(dm, s, "file a claim, policy HIP-2023-100003", "dengue, admitted on 1 June 2026")
    assert "[GEN-7.1]" in r[-1] and "can't register" in r[-1]
    assert "can't register" in dm.handle(s, "yes") or s.claim_id is None


def test_out_of_scope_and_medical_advice_keep_the_task(make):
    dm, s = make()
    dm.handle(s, "file a claim, policy HIP-2024-100001")
    r = dm.handle(s, "what's the weather today")
    assert "outside what I can help with" in r and "What treatment" in r
    r = dm.handle(s, "which medicine should I take for fever")
    assert "can't give medical advice" in r


def test_policy_question_is_answered_with_citation(make):
    dm, s = make()
    dm.handle(s, "file a claim, policy HIP-2022-100004")
    r = dm.handle(s, "what is the co-pay for senior citizens?")
    assert "[GLD-5.1]" in r          # Gold plan clause, because the policy is Gold


def test_coverage_check_then_file_claim(make):
    dm, s = make()
    r = chat(dm, s, "Is angioplasty covered? My policy is HIP-2022-100004", "10 Oct")
    assert "co-payment" in r[-1] and "Would you like me to file a claim" in r[-1]
    r = dm.handle(s, "yes")
    assert s.goal == "file_claim" and "discharge date" in r


def test_claim_status_lookup(make):
    dm, s = make()
    chat(dm, s, "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                "discharged 23 Nov, reimbursement, total 85000", "all", "yes")
    cid = s.claim_id
    other = DialogueState("other-user")
    assert f"Claim {cid}: status REGISTERED" in dm.handle(other, f"status of {cid}")
    assert "couldn't find a claim" in dm.handle(other, "status of CLM-2026-999999")


def test_cancel_clears_everything(make):
    dm, s = make()
    dm.handle(s, "file a claim, policy HIP-2024-100001")
    assert "cancelled" in dm.handle(s, "cancel")
    assert s.goal is None and s.slots == {}


def test_future_admission_rejected(make):
    dm, s = make()
    dm.handle(s, "claim for dengue, policy HIP-2024-100001")
    assert "in the future" in dm.handle(s, "admitted on 20 Dec 2026")