
"""Tests for dialogue state, dependency invalidation and persistence (Sheetal Prakash Baranwal: 2025AA05353)."""
from datetime import date

from claim_assistant.state import DialogueState, SessionStore


def test_new_value_is_not_reported_as_change():
    s = DialogueState()
    assert s.set_slot("treatment", "DENGUE") is None
    assert s.slots["treatment"] == "DENGUE"


def test_correction_reports_old_and_new():
    s = DialogueState()
    s.set_slot("admission_date", date(2026, 11, 3))
    assert s.set_slot("admission_date", date(2026, 11, 4)) == ("admission_date", date(2026, 11, 3), date(2026, 11, 4))


def test_change_clears_dependent_results_and_confirmation():
    s = DialogueState()
    s.derived.update(policy={"plan": "GOLD"}, coverage={"decision": "COVERED"}, doc_status={"missing": []})
    s.awaiting_confirmation = True
    s.set_slot("claim_type", "cashless")
    assert "coverage" not in s.derived and "doc_status" not in s.derived
    assert "policy" in s.derived                 # not dependent on claim type
    assert s.awaiting_confirmation is False      # must confirm again


def test_new_policy_resets_patient():
    s = DialogueState()
    s.set_slot("policy_number", "HIP-2024-100001")
    s.slots["member_id"] = "M1"
    s.set_slot("policy_number", "HIP-2025-100002")
    assert "member_id" not in s.slots


def test_last_date_slot_tracks_latest_date():
    s = DialogueState()
    s.set_slot("admission_date", date(2026, 11, 3))
    s.set_slot("discharge_date", date(2026, 11, 6))
    assert s.last_date_slot == "discharge_date"


def test_reset_keeps_session_and_history():
    s = DialogueState(session_id="abc")
    s.add_turn("user", "hi")
    s.set_slot("treatment", "DENGUE")
    s.reset()
    assert s.session_id == "abc" and s.slots == {} and len(s.history) == 1


def test_save_and_load_round_trip(tmp_path):
    store = SessionStore(tmp_path)
    s = DialogueState(session_id="user-1", goal="file_claim")
    s.set_slot("admission_date", date(2026, 11, 3))
    s.derived["policy"] = {"plan": "GOLD"}
    store.save(s)
    loaded = store.load("user-1")
    assert loaded.goal == "file_claim"
    assert loaded.slots["admission_date"] == date(2026, 11, 3)   # date restored, not a string
    assert loaded.derived["policy"]["plan"] == "GOLD"


def test_unknown_session_starts_empty(tmp_path):
    assert SessionStore(tmp_path).load("new").goal is None


def test_session_id_is_sanitised(tmp_path):
    store = SessionStore(tmp_path)
    store.save(DialogueState(session_id="../../etc/passwd"))
    assert all(p.parent == tmp_path for p in tmp_path.iterdir())
