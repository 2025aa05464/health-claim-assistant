"""Coverage check: apply the sample policy clauses to one claim, with citations.

Owner: Member 3 (retrieval + coverage).

The engine is deterministic: every finding is produced by a rule tied to a
clause ID in data/policy_clauses.json, and the clause text is attached to
the result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from claim_assistant.services import load_json


COVERED = "COVERED"
PARTIAL = "PARTIALLY_COVERED"
NOT_COVERED = "NOT_COVERED"


@dataclass
class Finding:
    clause_id: str
    effect: str
    message: str


@dataclass
class CoverageResult:
    decision: str
    findings: list[Finding] = field(default_factory=list)
    claimed_amount: int | None = None
    payable_estimate: int | None = None
    clauses: dict = field(default_factory=dict)

    @property
    def citations(self) -> list[str]:
        return list(dict.fromkeys(f.clause_id for f in self.findings))


def months_between(start: date, end: date) -> int:
    """Calculate completed months between two dates."""
    m = (end.year - start.year) * 12 + (end.month - start.month)

    if end.day < start.day:
        m -= 1

    return m


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - (
        (on.month, on.day) < (dob.month, dob.day)
    )


def _d(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


class CoverageEngine:

    def __init__(self):
        self.clauses = {
            c["clause_id"]: c
            for c in load_json("policy_clauses.json")
        }

        self.treatments = {
            t["code"]: t
            for t in load_json("treatments.json")
        }

    def check(
        self,
        policy: dict,
        member: dict,
        treatment_code: str,
        admission_date,
        accident: bool = False,
        claimed_amount: int | None = None,
        claim_type: str | None = None,
        discharge_date=None,
        today: date | None = None
    ) -> CoverageResult:

        today = today or date.today()

        plan = policy["plan"]
        pfx = "SLV" if plan == "SILVER" else "GLD"

        t = self.treatments[treatment_code]

        adm = _d(admission_date)
        start = _d(policy["start_date"])
        end = _d(policy["end_date"])

        tenure = months_between(start, adm)

        findings: list[Finding] = []
        excluded = False
        limits: list[int] = []

        def add(cid: str, effect: str, msg: str):
            nonlocal excluded

            findings.append(Finding(cid, effect, msg))

            if effect == "excluded":
                excluded = True

        # 1. Policy in force
        if not (start <= adm <= end) or (
            policy["status"] != "ACTIVE" and adm > end
        ):
            add(
                "GEN-7.1",
                "excluded",
                f"The policy ({policy['status'].lower()}, "
                f"valid {start:%d %b %Y} to {end:%d %b %Y}) "
                f"was not in force on the admission date "
                f"{adm:%d %b %Y}."
            )

        # 2. Permanent exclusions
        # Accident can lift these exclusions.
        if t["exclusion_clause"] and not accident:
            add(
                t["exclusion_clause"],
                "excluded",
                f"{t['name']} is excluded under this policy."
            )

        elif t["exclusion_clause"] and accident:
            add(
                t["exclusion_clause"],
                "ok",
                f"{t['name']} is normally excluded, but treatment "
                f"needed because of an accident is allowed."
            )

        # 3. Plan-specific rules for OPD and maternity
        if t["care_type"] == "opd" and not t["exclusion_clause"]:

            if plan == "SILVER":
                add(
                    "SLV-3.3",
                    "excluded",
                    "Out-patient treatment is not covered "
                    "under the Silver plan."
                )

            else:
                add(
                    "GLD-4.1",
                    "limit",
                    "Out-patient treatment is covered up to "
                    "Rs 10,000 per policy year."
                )

                limits.append(10000)

        if t["care_type"] == "maternity":

            if plan == "SILVER":
                add(
                    "SLV-4.3",
                    "excluded",
                    "Maternity is not covered under the Silver plan."
                )

            elif tenure < 24:
                add(
                    "GLD-4.3",
                    "excluded",
                    f"Maternity needs 24 months of cover; "
                    f"this policy had {tenure} months "
                    f"on the admission date."
                )

            else:
                add(
                    "GLD-4.3",
                    "limit",
                    "Maternity is covered up to Rs 50,000 per delivery."
                )

                limits.append(50000)

        # 4. Initial 30-day waiting period
        if (adm - start).days < 30 and not accident:
            add(
                "GEN-2.1",
                "excluded",
                f"Admission was {(adm - start).days} days after "
                f"the policy started; illnesses in the first "
                f"30 days are not covered."
            )

        # 5. Specified illness waiting period
        if t["specified_illness"]:

            if tenure < 24:
                add(
                    "GEN-2.2",
                    "excluded",
                    f"{t['name']} has a 24-month waiting period; "
                    f"the policy had {tenure} months of cover "
                    f"on the admission date."
                )

            else:
                add(
                    "GEN-2.2",
                    "ok",
                    f"The 24-month waiting period for "
                    f"{t['name'].lower()} is complete "
                    f"({tenure} months)."
                )

        # 6. Pre-existing disease waiting period
        ped = sorted(
            set(member.get("declared_ped", []))
            & set(t["related_conditions"])
        )

        if ped:
            need = 36 if plan == "SILVER" else 24
            cid = f"{pfx}-2.3"

            if tenure < need:
                add(
                    cid,
                    "excluded",
                    f"This treatment relates to a declared "
                    f"pre-existing condition ({', '.join(ped)}), "
                    f"which needs {need} months of cover; "
                    f"the policy had {tenure}."
                )

            else:
                add(
                    cid,
                    "ok",
                    f"Related pre-existing condition "
                    f"({', '.join(ped)}) is past its "
                    f"{need}-month waiting period."
                )

        # 7. Base cover
        if excluded:
            pass

        elif t["care_type"] == "inpatient":
            add(
                "GEN-1.1",
                "ok",
                "In-patient hospitalisation (24 hours or more) "
                "is covered up to the available sum insured."
            )

        elif t["care_type"] == "daycare":
            add(
                "GEN-1.2",
                "ok",
                f"{t['name']} is a listed day-care procedure."
            )

        # 8. Sub-limit, co-payment and available sum insured
        if t["sub_limit"] and not excluded:
            add(
                t["sub_limit"]["clause_id"],
                "limit",
                f"{t['name']} is payable up to "
                f"Rs {t['sub_limit']['amount']:,}."
            )

            limits.append(t["sub_limit"]["amount"])

        dob = _d(member["dob"])
        copay = 0

        if age_on(dob, adm) >= 60 and not excluded:

            copay = 20 if plan == "SILVER" else 10

            add(
                f"{pfx}-5.1",
                "copay",
                f"The patient was {age_on(dob, adm)} "
                f"on admission, so a {copay}% "
                f"co-payment applies."
            )

        available = (
            policy["sum_insured"]
            - policy.get("used_this_year", 0)
        )

        # 9. Claim procedure checks
        # These are warnings, not exclusions.
        if claim_type == "reimbursement" and discharge_date:

            days = (today - _d(discharge_date)).days

            if days > 30:
                add(
                    "GEN-6.1",
                    "warning",
                    f"Reimbursement claims are due within "
                    f"30 days of discharge; it has been {days} days."
                )

        elif claim_type == "cashless":
            add(
                "GEN-6.1",
                "warning",
                "Cashless claims need pre-authorisation "
                "at a network hospital."
            )

        # Calculate payable estimate
        payable = None

        if claimed_amount is not None:

            if excluded:
                payable = 0

            else:
                payable = min([claimed_amount] + limits)

                payable = int(
                    round(payable * (100 - copay) / 100)
                )

                payable = max(0, min(payable, available))

        # Determine final coverage decision
        if excluded:
            decision = NOT_COVERED

        elif payable is not None and payable < claimed_amount:
            decision = PARTIAL

        else:
            decision = COVERED

        # Attach original clauses for citations
        used = {
            f.clause_id: self.clauses[f.clause_id]
            for f in findings
        }

        return CoverageResult(
            decision,
            findings,
            claimed_amount,
            payable,
            used
        )