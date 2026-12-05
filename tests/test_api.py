"""Tests for the HTTP API and CLI (Member 4)."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from claim_assistant import cli
from claim_assistant.api import create_app
from claim_assistant.dialogue import DialogueManager
from claim_assistant.services import ClaimService, PolicyService
from claim_assistant.state import SessionStore

TODAY = date(2026, 12, 5)


@pytest.fixture
def client(tmp_path):
    dm = DialogueManager(PolicyService(failure_mode="none"),
                         ClaimService(store_path=tmp_path / "claims.json", failure_mode="none"), today=TODAY)
    return TestClient(create_app(dm=dm, store=SessionStore(tmp_path / "sessions")))


def post(client, sid, msg):
    r = client.post("/chat", json={"session_id": sid, "message": msg})
    assert r.status_code == 200
    return r.json()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_full_claim_over_http(client):
    post(client, "u1", "claim for appendix surgery, policy HIP-2024-100001, admitted 20 Nov, "
                       "discharged 23 Nov, reimbursement, total 85000")
    j = post(client, "u1", "all")
    assert j["awaiting_confirmation"] is True
    j = post(client, "u1", "yes")
    assert j["claim_id"].startswith("CLM-")
    claim = client.get(f"/claims/{j['claim_id']}").json()
    assert claim["status"] == "REGISTERED" and claim["claimed_amount"] == 85000


def test_sessions_are_independent(client):
    post(client, "a", "file a claim, policy HIP-2024-100001")
    j = post(client, "b", "hello")
    assert j["slots"] == {} and j["goal"] is None


def test_state_persists_between_requests(client):
    post(client, "p", "file a claim, policy HIP-2024-100001")
    assert client.get("/sessions/p").json()["slots"]["policy_number"] == "HIP-2024-100001"


def test_reset_session(client):
    post(client, "r", "file a claim, policy HIP-2024-100001")
    client.delete("/sessions/r")
    assert client.get("/sessions/r").json()["slots"] == {}


def test_unknown_claim_is_404(client):
    assert client.get("/claims/CLM-2026-999999").status_code == 404


def test_message_length_is_limited(client):
    r = client.post("/chat", json={"session_id": "x", "message": "a" * 2000})
    assert r.status_code == 422


def test_chat_page_served(client):
    assert "Claim Assistant" in client.get("/").text


def test_cli_runs_a_short_conversation(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SESSION_DIR", str(tmp_path / "s"))
    monkeypatch.setenv("CLAIM_STORE_PATH", str(tmp_path / "claims.json"))
    inputs = iter(["file a claim, policy HIP-2024-100001", "/state", "/quit"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))
    cli.main(["--session", "t", "--today", "2026-12-05"])
    out = capsys.readouterr().out
    assert "Found policy HIP-2024-100001" in out and '"goal": "file_claim"' in out
