"""Tests for clause retrieval and the coverage engine (Member 3)."""

from datetime import date

import pytest

from claim_assistant.coverage import (
    COVERED,
    NOT_COVERED,
    PARTIAL,
    CoverageEngine,
    age_on,
    months_between,
)
from claim_assistant.retrieval import ClauseRetriever, cite
from claim_assistant.services import PolicyService


TODAY = date(2026, 12, 5)


@pytest.fixture(scope="module")
def engine():
    return CoverageEngine()


@pytest.fixture(scope="module")
def policies():
    return PolicyService(failure_mode="none")


def check(engine, policies, policy_no, member_id, treatment, adm, **kw):
    p = policies.get_policy(policy_no)
    m = next(
        x for x in p["members"]
        if x["member_id"] == member_id
    )
    return engine.check(p, m, treatment, adm, today=TODAY, **kw)


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def test_months_between():
    assert months_between(
        date(2025, 9, 1), date(2026, 11, 3)
    ) == 14

    assert months_between(
        date(2025, 9, 15), date(2025, 10, 14)
    ) == 0


def test_age_on():
    assert age_on(
        date(1961, 3, 2), date(2026, 3, 1)
    ) == 64

    assert age_on(
        date(1961, 3, 2), date(2026, 3, 2)
    ) == 65


# --------------------------------------------------
# Coverage rules
# --------------------------------------------------

def test_happy_path_covered(engine, policies):
    r = check(
        engine, policies,
        "HIP-2024-100001", "M1",
        "APPENDECTOMY", "2026-11-20",
        claimed_amount=85000
    )

    assert r.decision == COVERED
    assert r.payable_estimate == 85000
    assert "GEN-1.1" in r.citations


def test_specified_illness_waiting_period(engine, policies):
    r = check(
        engine, policies,
        "HIP-2025-100002", "M2",
        "CATARACT", "2026-11-03",
        claimed_amount=60000
    )

    assert r.decision == NOT_COVERED
    assert r.payable_estimate == 0
    assert r.citations == ["GEN-2.2"]


def test_cataract_sub_limit(engine, policies):
    r = check(
        engine, policies,
        "HIP-2024-100001", "M1",
        "CATARACT", "2026-11-03",
        claimed_amount=60000
    )

    assert r.decision == PARTIAL
    assert r.payable_estimate == 40000
    assert "GEN-4.2" in r.citations


def test_pre_existing_disease_waiting(engine, policies):
    r = check(
        engine, policies,
        "HIP-2025-100002", "M2",
        "DIALYSIS", "2026-11-03"
    )

    assert r.decision == NOT_COVERED
    assert "GLD-2.3" in r.citations


def test_senior_copay(engine, policies):
    r = check(
        engine, policies,
        "HIP-2022-100004", "M1",
        "ANGIOPLASTY", "2026-10-10",
        claimed_amount=300000
    )

    assert r.decision == PARTIAL
    assert r.payable_estimate == 270000
    assert "GLD-5.1" in r.citations


def test_lapsed_policy(engine, policies):
    r = check(
        engine, policies,
        "HIP-2023-100003", "M1",
        "DENGUE", "2026-06-01"
    )

    assert r.decision == NOT_COVERED
    assert r.citations == ["GEN-7.1"]


def test_initial_waiting_but_accident_allowed(engine, policies):
    illness = check(
        engine, policies,
        "HIP-2025-100002", "M1",
        "DENGUE", "2025-09-10"
    )

    accident = check(
        engine, policies,
        "HIP-2025-100002", "M3",
        "FRACTURE", "2025-09-10",
        accident=True
    )

    assert illness.decision == NOT_COVERED
    assert "GEN-2.1" in illness.citations
    assert accident.decision == COVERED


def test_exclusions(engine, policies):
    assert check(
        engine, policies,
        "HIP-2024-100001", "M1",
        "COSMETIC", "2026-06-01"
    ).decision == NOT_COVERED

    assert check(
        engine, policies,
        "HIP-2024-100001", "M1",
        "OPD_CONSULT", "2026-06-01"
    ).decision == NOT_COVERED

    gold_opd = check(
        engine, policies,
        "HIP-2025-100002", "M1",
        "OPD_CONSULT", "2026-06-01",
        claimed_amount=15000
    )

    assert gold_opd.payable_estimate == 10000


def test_late_reimbursement_is_a_warning_not_a_rejection(
    engine, policies
):
    r = check(
        engine, policies,
        "HIP-2024-100001", "M1",
        "APPENDECTOMY", "2026-09-01",
        claim_type="reimbursement",
        discharge_date="2026-09-05"
    )

    assert r.decision == COVERED

    assert any(
        f.clause_id == "GEN-6.1"
        and f.effect == "warning"
        for f in r.findings
    )


def test_every_citation_is_a_real_clause(engine, policies):
    r = check(
        engine, policies,
        "HIP-2022-100004", "M1",
        "ANGIOPLASTY", "2026-10-10",
        claimed_amount=300000
    )

    for cid in r.citations:
        assert cid in engine.clauses
        assert cid in r.clauses


# --------------------------------------------------
# Retrieval
# --------------------------------------------------

@pytest.fixture(scope="module")
def retriever():
    return ClauseRetriever()


@pytest.mark.parametrize("query,plan,top", [
    (
        "what is the ambulance limit",
        "SILVER",
        "GEN-1.4"
    ),
    (
        "waiting period for pre-existing disease",
        "GOLD",
        "GLD-2.3"
    ),
    (
        "waiting period for pre-existing disease",
        "SILVER",
        "SLV-2.3"
    ),
    (
        "co-pay for senior citizens",
        "GOLD",
        "GLD-5.1"
    ),
    (
        "deadline to submit reimbursement claim",
        None,
        "GEN-6.1"
    ),
    (
        "is maternity covered",
        "SILVER",
        "SLV-4.3"
    ),
])
def test_retrieval_top_hit(retriever, query, plan, top):
    assert retriever.search(query, plan)[0][0]["clause_id"] == top


def test_retrieval_respects_plan(retriever):
    for clause, _ in retriever.search(
        "pre-existing waiting period",
        plan="SILVER",
        k=10
    ):
        assert "SILVER" in clause["plans"]


def test_retrieval_returns_nothing_for_unrelated_question(retriever):
    assert retriever.search("who won the cricket match") == []


def test_cite_format(retriever):
    assert cite(
        retriever.get("GEN-1.4")
    ).startswith("[GEN-1.4] Road ambulance:")