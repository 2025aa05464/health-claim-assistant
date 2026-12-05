"""Tests for intent classification and slot extraction (Member 1)."""
from datetime import date

import pytest

from claim_assistant.nlu import NLU

TODAY = date(2026, 12, 5)  # a Saturday; fixed so relative dates are reproducible


@pytest.fixture(scope="module")
def nlu():
    return NLU()


def test_several_details_in_one_message(nlu):
    r = nlu.parse("I want to file a claim for my wife's cataract surgery, policy HIP-2025-100002", today=TODAY)
    assert r.intent == "file_claim"
    assert r.slots["policy_number"] == "HIP-2025-100002"
    assert r.slots["treatment"] == "CATARACT"
    assert r.slots["relation"] == "spouse"


def test_admission_and_discharge_dates(nlu):
    r = nlu.parse("she was admitted on 3 Nov 2026 and discharged on 6/11/2026", today=TODAY)
    assert r.slots["admission_date"] == date(2026, 11, 3)
    assert r.slots["discharge_date"] == date(2026, 11, 6)  # dd/mm (Indian format)


def test_weekday_correction(nlu):
    r = nlu.parse("make it Friday instead", today=TODAY)
    assert r.is_correction
    assert r.slots["date"] == date(2026, 12, 4)  # most recent Friday


@pytest.mark.parametrize("text,expected", [
    ("the bill was Rs 1.2 lakh", 120000),
    ("total amount 85,000", 85000),
    ("spent 45k", 45000),
    ("₹ 92,500", 92500),
])
def test_amount_formats(nlu, text, expected):
    assert nlu.parse(text, today=TODAY).slots["claimed_amount"] == expected


def test_bare_number_needs_context(nlu):
    assert "claimed_amount" not in nlu.parse("45000", today=TODAY).slots
    assert nlu.parse("45000", expected="claimed_amount", today=TODAY).slots["claimed_amount"] == 45000


def test_policy_number_digits_not_read_as_amount(nlu):
    r = nlu.parse("policy HIP-2024-100001", today=TODAY)
    assert r.slots == {"policy_number": "HIP-2024-100001"}


def test_invalid_policy_number_is_flagged(nlu):
    r = nlu.parse("my policy number is 12345", today=TODAY)
    assert r.slots.get("policy_number_invalid") == "12345"
    assert "policy_number" not in r.slots


def test_documents_with_negation(nlu):
    r = nlu.parse("I have the discharge summary and final bill but not the FIR", today=TODAY)
    assert r.slots["documents_have"] == ["discharge_summary", "final_bill"]
    assert r.slots["documents_missing"] == ["fir_or_mlc"]


def test_discharged_word_is_not_a_document(nlu):
    r = nlu.parse("I was discharged on 6 Nov", today=TODAY)
    assert "documents_have" not in r.slots
    assert r.slots["discharge_date"] == date(2026, 11, 6)


@pytest.mark.parametrize("text,intent", [
    ("yes", "confirm"), ("no", "deny"), ("hi", "greet"), ("cancel", "cancel"),
    ("is knee replacement covered?", "check_coverage"),
    ("what is the ambulance limit", "policy_question"),
    ("what documents do i need", "check_documents"),
    ("status of CLM-2026-000001", "claim_status"),
    ("what's the weather today", "out_of_scope"),
    ("which medicine should I take for fever", "out_of_scope"),
])
def test_intents(nlu, text, intent):
    assert nlu.parse(text, today=TODAY).intent == intent


def test_no_with_new_value_is_a_correction(nlu):
    r = nlu.parse("no, the amount is 90000", today=TODAY)
    assert r.is_correction and r.slots["claimed_amount"] == 90000


def test_accident_and_fracture(nlu):
    r = nlu.parse("I fell from the stairs and broke my arm", today=TODAY)
    assert r.slots["treatment"] == "FRACTURE" and r.slots["accident"] is True


# ---- regression tests for defects found while integrating with the dialogue manager (Step 6)
def test_negated_treatment_is_ignored(nlu):
    assert nlu.parse("sorry, it was dengue not cataract", today=TODAY).slots["treatment"] == "DENGUE"
    assert nlu.parse("dengue instead of cataract", today=TODAY).slots["treatment"] == "DENGUE"


@pytest.mark.parametrize("text,slot", [("all", "documents_all"), ("all of them", "documents_all"),
                                       ("none", "documents_none")])
def test_short_document_answers(nlu, text, slot):
    r = nlu.parse(text, expected="documents", today=TODAY)
    assert r.slots.get(slot) is True and r.intent == "provide_info"


def test_correction_date_is_not_forced_into_expected_slot(nlu):
    r = nlu.parse("make it Friday instead", expected="discharge_date", today=TODAY)
    assert "discharge_date" not in r.slots and r.slots["date"] == date(2026, 12, 4)


@pytest.mark.parametrize("text", ["he broke his arm", "she fractured her left wrist", "my son broke a bone"])
def test_fracture_phrases_with_any_pronoun(nlu, text):
    # defect D4, found by scenario UC5 in scripts/run_scenarios.py
    assert nlu.parse(text, today=TODAY).slots["treatment"] == "FRACTURE"


def test_everything_except(nlu):
    # defect D5, found by scenario UC5: "except" was ignored
    r = nlu.parse("I have everything except the FIR", expected="documents", today=TODAY)
    assert r.slots["documents_all"] is True and r.slots["documents_missing"] == ["fir_or_mlc"]
