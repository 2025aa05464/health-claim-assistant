"""Dialogue manager: runs the conversation turn by turn.

Owner: Sheetal Prakash Baranwal (Student ID 2025AA05353) (dialogue state + dialogue manager).

For each user message, handle() does:
1. NLU   - intent + slots, given the slot we asked for last (context)
2. Global intents - cancel, help, greet, goodbye, out-of-scope, unknown
3. Side questions - policy questions (retrieval), claim status lookup.
     These are answered without losing the task in progress.
4. Update state - validate each new value (mock lookup / rules) and apply
     corrections; dependent results are cleared by DialogueState.set_slot()
5. Confirmation - yes/no when a claim is waiting for confirmation
6. Next action - recompute coverage/documents if needed, then either ask
     for the next missing detail, ask for confirmation, or finish the task

Every claim ID or coverage statement in a reply comes from a service call
or the coverage engine; the manager never makes one up.
"""
from __future__ import annotations

import re
from datetime import date

from claim_assistant.coverage import COVERED, NOT_COVERED, PARTIAL, CoverageEngine
from claim_assistant.documents import DocumentChecker
from claim_assistant.nlu import NLU, MEDICAL_ADVICE_RE
from claim_assistant.retrieval import ClauseRetriever, cite
from claim_assistant.services import (
    ClaimService, InvalidRequestError, PolicyService, RecordNotFoundError, ServiceUnavailableError,
)
from claim_assistant.state import DATE_SLOTS, REQUIRED_SLOTS, DialogueState

ACCIDENT_RELEVANT = {"FRACTURE", "DENTAL", "COSMETIC"}
MAX_ATTEMPTS = 3

QUESTIONS = {
    "policy_number": "What is your policy number? (format HIP-YYYY-NNNNNN, e.g. HIP-2024-100001)",
    "treatment": "What treatment or procedure was it for? (e.g. appendix surgery, cataract, fracture, dengue)",
    "admission_date": "On what date was the patient admitted?",
    "discharge_date": "And what was the discharge date?",
    "accident": "Was this treatment needed because of an accident? (yes/no)",
    "claim_type": "Is this a cashless claim (the hospital bills the insurer) or reimbursement "
                  "(you paid and want the money back)?",
    "claimed_amount": "What is the total bill amount you are claiming?",
    "claim_id": "What is the claim ID? (format CLM-YYYY-NNNNNN)",
}
DECISION_TEXT = {
    COVERED: "COVERED",
    PARTIAL: "PARTIALLY COVERED",
    NOT_COVERED: "NOT COVERED",
}
SLOT_LABELS = {
    "policy_number": "policy number", "member_id": "patient", "treatment": "treatment",
    "admission_date": "admission date", "discharge_date": "discharge date", "accident": "accident",
    "claim_type": "claim type", "claimed_amount": "claimed amount", "documents": "documents",
}


def fmt_date(d: date) -> str:
    return d.strftime("%d %b %Y")


def fmt_money(x: int) -> str:
    return f"Rs {x:,}"


class DialogueManager:
    def __init__(self, policy_service: PolicyService | None = None, claim_service: ClaimService | None = None,
                 today: date | None = None):
        self.nlu = NLU()
        self.policies = policy_service or PolicyService()
        self.claims = claim_service or ClaimService()
        self.coverage = CoverageEngine()
        self.retriever = ClauseRetriever()
        self.docs = DocumentChecker()
        self.treatments = self.coverage.treatments
        self._today = today

    @property
    def today(self) -> date:
        return self._today or date.today()

    # =================================================================== main entry
    def handle(self, state: DialogueState, text: str) -> str:
        state.add_turn("user", text)
        reply = self._handle(state, text.strip())
        state.add_turn("assistant", reply)
        return reply

    def _handle(self, state: DialogueState, text: str) -> str:
        if not text:
            return "Please type a message. " + self._next_question_text(state)
        r = self.nlu.parse(text, expected=state.expected, today=self.today)
        intent, slots = r.intent, r.slots
        out: list[str] = []

        # ---- 2. global intents
        if intent == "cancel":
            state.reset()
            return "Okay, I've cancelled that and cleared the details. Nothing was submitted. " \
                   "How else can I help?"
        if intent == "help":
            return self._help() + ("\n" + self._next_question_text(state) if state.goal else "")
        if intent == "greet" and not state.goal:
            return ("Hello! I'm the health insurance claim assistant. I can file a claim, check whether a "
                    "treatment is covered under your policy (with the policy clauses), tell you which "
                    "documents you need, and look up a claim's status. What would you like to do?")
        if intent == "goodbye":
            if state.claim_id:
                return f"You're welcome. Your claim {state.claim_id} is registered. Goodbye!"
            if state.goal and state.slots:
                return "Okay. Your claim has NOT been submitted. Come back any time to finish it. Goodbye!"
            return "You're welcome. Goodbye!"
        if intent == "out_of_scope":
            if MEDICAL_ADVICE_RE.search(text):
                msg = ("I can't give medical advice or a diagnosis. Please speak to your doctor about that. "
                       "I can help with your insurance claim, coverage and documents.")
            else:
                msg = ("Sorry, that's outside what I can help with. I handle health insurance claims: filing a "
                       "claim, checking coverage, required documents and claim status.")
            return msg + self._resume(state)
        understood_name = state.expected == "member_id" and state.derived.get("policy") \
            and self._names_in(text, state.derived["policy"])
        if not slots and not understood_name and (intent in ("unknown", "greet") or (
                intent == "provide_info" and state.expected not in (None, "member_id"))):
            n = state.fail(state.expected or "_none")
            msg = "Sorry, I didn't understand that."
            if n >= MAX_ATTEMPTS and not state.expected:
                msg += " You can type 'help' to see what I can do, or 'cancel' to start over."
            return msg + self._resume(state)

        # ---- 3. side questions (task in progress is kept)
        if intent == "policy_question":
            return self._answer_policy_question(state, text) + self._resume(state)
        if intent == "claim_status" or "claim_id" in slots:
            if "claim_id" in slots:
                return self._claim_status(slots["claim_id"]) + self._resume(state)
            if not state.goal:
                state.goal = "claim_status"

        # ---- set / switch goal
        if intent in ("file_claim", "check_coverage", "check_documents"):
            if state.goal != intent:
                if state.claim_id:          # previous task finished -> start fresh
                    state.reset()
                state.goal = intent
                state.claim_id = None
        if state.goal is None and slots:
            state.goal = "check_coverage" if intent == "check_coverage" else "file_claim"
            out.append("I'll help you file a claim.")
        if state.goal is None:
            return ("I can file a claim, check coverage, list required documents or look up a claim status. "
                    "What would you like to do?")

        # ---- 5a. yes / no answers
        if intent in ("confirm", "deny"):
            yes = intent == "confirm"
            if state.awaiting_confirmation:
                if yes:
                    return self._submit(state)
                state.awaiting_confirmation = False
                state.expected = None
                return "No problem. Nothing has been submitted. What would you like to change?"
            if state.expected == "accident":
                slots = {**slots, "accident": yes}
            elif state.expected == "offer_file_claim":
                state.expected = None
                if yes:
                    state.goal = "file_claim"
                    out.append("Okay, let's file the claim. I'll keep the details you already gave.")
                else:
                    return "Alright. Is there anything else I can help with?"
            elif state.expected == "documents" and not yes:
                slots = {**slots, "documents_none": True}
            elif state.expected == "documents" and yes:
                slots = {**slots, "documents_all": True}

        # ---- 4. apply new details (with validation and correction handling)
        changes, problems = self._apply_slots(state, slots, text, r.is_correction)
        out.extend(state.derived.pop("ack", []))
        out.extend(problems)
        noted = [n for n in state.derived.pop("noted", []) if n not in ("documents",)]
        member_new = "member_id" in noted
        if member_new or (state.has("member_id") and "policy_number" in slots and len(
                state.derived.get("policy", {}).get("members", [])) > 1 and state.slots.get("member_id")):
            noted = [n for n in noted if n != "member_id"]
            out.append(f"Patient: {self._show(state, 'member_id', state.slots['member_id'])}.")
        if noted:
            out.append("Noted: " + ", ".join(f"{SLOT_LABELS.get(n, n)} {self._show(state, n, state.slots[n])}"
                                              for n in noted) + ".")
        for name, old, new in changes:
            out.append(f"Updated the {SLOT_LABELS.get(name, name)} from {self._show(state, name, old)} "
                       f"to {self._show(state, name, new)}.")
        if changes and any(n in ("policy_number", "member_id", "treatment", "admission_date", "discharge_date",
                                 "accident", "claim_type", "claimed_amount") for n, _, _ in changes):
            if "coverage" not in state.derived and self._coverage_ready(state):
                out.append("Re-checking coverage with the new details.")

        if problems and not changes and not self._made_progress(slots):
            return " ".join(out) + self._resume(state, prefix="\n")

        # ---- 6. next action
        out.extend(self._advance(state, corrected=bool(changes)))
        return "\n".join(p for p in out if p)

    # =================================================================== slot updates
    def _apply_slots(self, state: DialogueState, slots: dict, text: str, is_correction: bool):
        changes, problems = [], []
        state.derived["noted"] = []

        def setv(name, value):
            was_set = state.has(name)
            ch = state.set_slot(name, value)
            if ch:
                changes.append(ch)
            elif not was_set and state.has(name):
                state.derived["noted"].append(name)

        # policy number (lookup = validation against mock data)
        if "policy_number_invalid" in slots:
            state.fail("policy_number")
            problems.append(f"'{slots['policy_number_invalid']}' doesn't look like a valid policy number. "
                            f"It should look like HIP-2024-100001.")
        if "policy_number" in slots and slots["policy_number"] != state.slots.get("policy_number"):
            pn = slots["policy_number"]
            try:
                policy = self.policies.get_policy(pn)
            except RecordNotFoundError:
                state.fail("policy_number")
                problems.append(f"I couldn't find a policy with number {pn}. Please check the number on "
                                f"your policy document or e-card.")
            except ServiceUnavailableError:
                problems.append("Sorry, the policy system isn't responding right now, so I couldn't verify "
                                f"{pn}. Nothing has been saved. Please try again in a moment.")
            except InvalidRequestError as e:
                problems.append(str(e))
            else:
                setv("policy_number", pn)
                state.derived["policy"] = policy
                state.derived["noted"] = [n for n in state.derived["noted"] if n != "policy_number"]
                problems_ok = f"Found policy {pn}: {policy['plan'].title()} plan, holder {policy['holder']}."
                state.derived.setdefault("ack", []).append(problems_ok)
                if len(policy["members"]) == 1:
                    state.slots["member_id"] = policy["members"][0]["member_id"]

        # patient (needs the policy to know who is insured)
        policy = state.derived.get("policy")
        if policy and (slots.get("relation") or state.expected == "member_id" or self._names_in(text, policy)):
            member, issue = self._resolve_member(policy, text, slots.get("relation"))
            if member:
                setv("member_id", member["member_id"])
            elif issue and (state.expected == "member_id" or slots.get("relation")):
                problems.append(issue)
        elif slots.get("relation") and not policy:
            state.derived["pending_relation"] = slots["relation"]

        if "treatment" in slots:
            setv("treatment", slots["treatment"])
            t = self.treatments[slots["treatment"]]
            if t["care_type"] in ("daycare", "opd") and state.has("admission_date") \
                    and not state.has("discharge_date"):
                state.slots["discharge_date"] = state.slots["admission_date"]
                state.derived["auto_discharge"] = True
            elif t["care_type"] == "inpatient" and state.derived.pop("auto_discharge", False):
                state.slots.pop("discharge_date", None)   # day-care default no longer valid: ask for it

        # dates: explicit role, or a bare date resolved by context
        if "date" in slots:
            if is_correction and state.has(state.last_date_slot):
                target = state.last_date_slot      # "make it Friday instead" -> the date given last
            elif state.expected in DATE_SLOTS:
                target = state.expected
            elif state.has(state.last_date_slot):
                target = state.last_date_slot
            elif not state.has("admission_date"):
                target = "admission_date"
            else:
                target = "discharge_date"
            slots = {**slots, target: slots["date"]}
        for name in DATE_SLOTS:
            if name in slots:
                err = self._validate_date(state, name, slots[name])
                if err:
                    state.fail(name)
                    problems.append(err)
                else:
                    setv(name, slots[name])
                    t = self.treatments.get(state.slots.get("treatment"), {})
                    if name == "admission_date" and t.get("care_type") in ("daycare", "opd") \
                            and (not state.has("discharge_date") or state.derived.get("auto_discharge")):
                        state.slots["discharge_date"] = slots[name]
                        state.derived["auto_discharge"] = True
                    if name == "discharge_date":
                        state.derived.pop("auto_discharge", None)

        if "accident" in slots:
            setv("accident", bool(slots["accident"]))
        if "claim_type" in slots:
            setv("claim_type", slots["claim_type"])
        if "claimed_amount" in slots:
            amt = slots["claimed_amount"]
            if amt <= 0 or amt > 10_000_000:
                problems.append(f"{fmt_money(amt)} doesn't look right. Please give the total bill amount.")
            else:
                setv("claimed_amount", amt)

        # documents the user has (merged with what they said before)
        if any(k in slots for k in ("documents_have", "documents_missing", "documents_all", "documents_none")):
            if not state.has("claim_type") or not state.has("treatment"):
                state.derived["pending_docs"] = slots.get("documents_have", [])
            else:
                required = self.docs.required(state.slots["claim_type"], state.slots["treatment"],
                                              state.slots.get("accident", False))
                have = set(state.slots.get("documents") or [])
                if slots.get("documents_all"):
                    have |= set(required)
                have |= set(slots.get("documents_have", []))
                have -= set(slots.get("documents_missing", []))
                setv("documents", sorted(have))
        return changes, problems

    def _validate_date(self, state: DialogueState, name: str, d: date) -> str | None:
        if state.goal == "file_claim" and d > self.today:
            return f"The {SLOT_LABELS[name]} {fmt_date(d)} is in the future. For a claim it must be a past date."
        adm = state.slots.get("admission_date")
        dis = state.slots.get("discharge_date")
        if name == "discharge_date" and adm and d < adm:
            return f"The discharge date {fmt_date(d)} is before the admission date {fmt_date(adm)}."
        if name == "admission_date" and dis and d > dis and state.has("treatment") \
                and self.treatments[state.slots["treatment"]]["care_type"] == "inpatient":
            # keep admission, but the old discharge date no longer makes sense
            state.slots.pop("discharge_date", None)
        return None

    @staticmethod
    def _names_in(text: str, policy: dict) -> bool:
        low = text.lower()
        return any(re.search(rf"\b{re.escape(m['name'].split()[0].lower())}\b", low) for m in policy["members"])

    @staticmethod
    def _resolve_member(policy: dict, text: str, relation: str | None):
        members = policy["members"]
        low = text.lower()
        by_name = [m for m in members if re.search(rf"\b{re.escape(m['name'].split()[0].lower())}\b", low)]
        if len(by_name) == 1:
            return by_name[0], None
        if relation:
            by_rel = [m for m in members if m["relation"] == relation]
            if len(by_rel) == 1:
                return by_rel[0], None
            if len(by_rel) > 1:
                return None, f"More than one {relation} is insured on this policy. Which one: " \
                             f"{', '.join(m['name'] for m in by_rel)}?"
            return None, f"There's no insured {relation} on this policy. Insured members: " \
                         f"{', '.join(m['name'] for m in members)}."
        return None, "I couldn't match that to an insured member. Insured members: " \
                     f"{', '.join(m['name'] + ' (' + m['relation'] + ')' for m in members)}."

    @staticmethod
    def _made_progress(slots: dict) -> bool:
        return any(k in slots for k in ("treatment", "claim_type", "accident", "claimed_amount",
                                         "documents_have", "documents_all"))

    # =================================================================== deciding what to do next
    def _needed(self, state: DialogueState, slot: str) -> bool:
        """Is this slot still needed for the current goal?"""
        t = self.treatments.get(state.slots.get("treatment"), {})
        if slot == "discharge_date":
            return t.get("care_type") not in ("daycare", "opd") and not state.has(slot)
        if slot == "accident":
            if state.has("accident"):
                return False
            if state.slots.get("treatment") in ACCIDENT_RELEVANT:
                return True
            policy, adm = state.derived.get("policy"), state.slots.get("admission_date")
            if policy and adm and (adm - date.fromisoformat(policy["start_date"])).days < 30:
                return True              # accident matters for the 30-day initial waiting period
            return False
        if slot == "documents":
            return state.slots.get("documents") is None
        return not state.has(slot)

    def _missing(self, state: DialogueState) -> str | None:
        for slot in REQUIRED_SLOTS.get(state.goal, []):
            if self._needed(state, slot):
                return slot
        return None

    def _coverage_ready(self, state: DialogueState) -> bool:
        return all(state.has(s) for s in ("policy_number", "member_id", "treatment", "admission_date")) \
            and not self._needed(state, "accident")

    def _advance(self, state: DialogueState, corrected: bool = False) -> list[str]:
        out = []
        # carry over a relation / documents mentioned before we could use them
        if state.derived.get("policy") and "pending_relation" in state.derived and not state.has("member_id"):
            m, _ = self._resolve_member(state.derived["policy"], "", state.derived.pop("pending_relation"))
            if m:
                state.slots["member_id"] = m["member_id"]

        if state.goal == "claim_status":
            state.expected = "claim_id"
            return [QUESTIONS["claim_id"]]

        if state.goal in ("file_claim", "check_coverage") and self._coverage_ready(state) \
                and "coverage" not in state.derived:
            text = self._run_coverage(state)
            cov = state.derived["coverage"]
            # Show the result the first time, after a correction, or when the outcome changed.
            key = [cov["decision"], sorted({f["clause_id"] for f in cov["findings"]})]
            if corrected or key != state.derived.get("coverage_shown"):
                out.append(text)
                state.derived["coverage_shown"] = key
            if state.goal == "check_coverage":
                state.expected = "offer_file_claim"
                out.append("Would you like me to file a claim for this? (yes/no)")
                return out
            if cov["decision"] == NOT_COVERED:
                state.expected = None
                out.append("Because of this I can't register the claim as it stands. If any detail is wrong "
                           "(for example the admission date or the treatment), tell me the correct value and "
                           "I'll check again. Otherwise type 'cancel'.")
                return out
        elif state.goal == "file_claim" and state.derived.get("coverage", {}).get("decision") == NOT_COVERED:
            state.expected = None
            return out + ["The claim is still not covered with the current details. Correct a detail or type 'cancel'."]

        if state.goal in ("file_claim", "check_documents") and state.has("claim_type") \
                and state.has("treatment") and not self._needed(state, "accident") \
                and "pending_docs" in state.derived and state.slots.get("documents") is None:
            state.slots["documents"] = sorted(set(state.derived.pop("pending_docs")))

        if state.goal == "check_documents" and self._missing(state) is None:
            out.append(self._documents_text(state, list_only=state.slots.get("documents") is None))
            state.goal, state.expected = None, None
            out.append("Anything else? I can also file the claim for you.")
            return out

        nxt = self._missing(state)
        if nxt:
            state.expected = nxt
            out.append(self._question(state, nxt))
            return out

        # everything collected -> documents check + summary + confirmation
        if state.goal == "file_claim":
            out.append(self._documents_text(state))
            out.append(self._summary(state))
            out.append("Shall I register this claim? (yes/no)")
            state.awaiting_confirmation = True
            state.expected = "confirmation"
        return out

    def _question(self, state: DialogueState, slot: str) -> str:
        if slot == "member_id":
            members = state.derived["policy"]["members"]
            names = ", ".join(f"{m['name']} ({m['relation']})" for m in members)
            return f"This policy covers {names}. Who was the patient?"
        if slot == "documents":
            req = self.docs.required(state.slots["claim_type"], state.slots["treatment"],
                                     state.slots.get("accident", False))
            items = "\n".join(f"  - {self.docs.name(d)}" for d in req)
            return (f"For this claim the insurer needs these documents [GEN-6.2]:\n{items}\n"
                    "Which of these do you have? You can say 'all', or e.g. 'the bill and discharge summary "
                    "but not the FIR'.")
        if state.failed_attempts.get(slot, 0) >= MAX_ATTEMPTS:
            return QUESTIONS[slot] + " (If you're stuck, type 'help' or 'cancel'.)"
        return QUESTIONS[slot]

    def _next_question_text(self, state: DialogueState) -> str:
        if state.awaiting_confirmation:
            return "Shall I register this claim? (yes/no)"
        if state.expected == "offer_file_claim":
            return "Would you like me to file a claim for this? (yes/no)"
        if state.goal == "file_claim" and state.derived.get("coverage", {}).get("decision") == NOT_COVERED:
            return "The claim is not covered with the current details. Correct a detail or type 'cancel'."
        if state.goal:
            nxt = self._missing(state)
            if nxt:
                return self._question(state, nxt)
        return ""

    def _resume(self, state: DialogueState, prefix: str = "\n") -> str:
        q = self._next_question_text(state)
        return f"{prefix}{q}" if q else ""

    # =================================================================== actions
    def _run_coverage(self, state: DialogueState) -> str:
        policy = state.derived["policy"]
        member = next(m for m in policy["members"] if m["member_id"] == state.slots["member_id"])
        res = self.coverage.check(
            policy, member, state.slots["treatment"], state.slots["admission_date"],
            accident=state.slots.get("accident", False), claimed_amount=state.slots.get("claimed_amount"),
            claim_type=state.slots.get("claim_type"), discharge_date=state.slots.get("discharge_date"),
            today=self.today)
        state.derived["coverage"] = {
            "decision": res.decision, "payable_estimate": res.payable_estimate,
            "findings": [{"clause_id": f.clause_id, "effect": f.effect, "message": f.message} for f in res.findings],
        }
        return self._coverage_text(state)

    def _coverage_text(self, state: DialogueState) -> str:
        cov = state.derived["coverage"]
        t = self.treatments[state.slots["treatment"]]["name"]
        lines = [f"Coverage check for {t} ({state.derived['policy']['plan'].title()} plan): "
                 f"{DECISION_TEXT[cov['decision']]}"]
        for f in cov["findings"]:
            lines.append(f"  - [{f['clause_id']}] {f['message']}")
        if cov["payable_estimate"] is not None:
            lines.append(f"  Estimated payable: {fmt_money(cov['payable_estimate'])} of "
                         f"{fmt_money(state.slots['claimed_amount'])} claimed (final amount is decided by the insurer).")
        return "\n".join(lines)

    def _documents_text(self, state: DialogueState, list_only: bool = False) -> str:
        s = self.docs.check(state.slots["claim_type"], state.slots["treatment"], state.slots.get("accident", False),
                            have=state.slots.get("documents") or [])
        state.derived["doc_status"] = {"required": s.required, "received": s.received, "missing": s.missing}
        if list_only:
            items = "\n".join(f"  - {self.docs.name(d)}" for d in s.required)
            return f"Documents required for a {state.slots['claim_type']} claim for " \
                   f"{self.treatments[state.slots['treatment']]['name']} [GEN-6.2]:\n{items}"
        if s.complete:
            return "Documents: all required documents are available [GEN-6.2]."
        items = "\n".join(f"  - {self.docs.name(d)}" for d in s.missing)
        return f"Missing documents [GEN-6.2]. The claim can be registered, but it won't be processed until these " \
               f"are submitted:\n{items}"

    def _summary(self, state: DialogueState) -> str:
        sl = state.slots
        policy = state.derived["policy"]
        member = next(m for m in policy["members"] if m["member_id"] == sl["member_id"])
        cov = state.derived.get("coverage", {})
        lines = [
            "Please review your claim:",
            f"  Policy       : {sl['policy_number']} ({policy['plan'].title()}, holder {policy['holder']})",
            f"  Patient      : {member['name']} ({member['relation']})",
            f"  Treatment    : {self.treatments[sl['treatment']]['name']}"
            + (" (accident)" if sl.get("accident") else ""),
            f"  Admitted     : {fmt_date(sl['admission_date'])}"
            + (f", discharged {fmt_date(sl['discharge_date'])}" if sl.get("discharge_date") else ""),
            f"  Claim type   : {sl['claim_type']}",
            f"  Amount       : {fmt_money(sl['claimed_amount'])}",
        ]
        if cov:
            est = f", estimated payable {fmt_money(cov['payable_estimate'])}" if cov.get("payable_estimate") is not None else ""
            lines.append(f"  Coverage     : {DECISION_TEXT[cov['decision']]}{est} "
                         f"[{', '.join(dict.fromkeys(f['clause_id'] for f in cov['findings']))}]")
        missing = state.derived.get("doc_status", {}).get("missing", [])
        lines.append(f"  Documents    : {len(missing)} missing" if missing else "  Documents    : complete")
        return "\n".join(lines)

    def _submit(self, state: DialogueState) -> str:
        # Re-check coverage at submit time in case anything changed.
        if "coverage" not in state.derived:
            self._run_coverage(state)
        if state.derived["coverage"]["decision"] == NOT_COVERED:
            state.awaiting_confirmation = False
            return "I can't register this claim because it is not covered: " + self._coverage_text(state)
        sl = state.slots
        doc = state.derived.get("doc_status") or {}
        payload = {
            "policy_number": sl["policy_number"], "member_id": sl["member_id"],
            "treatment_code": sl["treatment"], "admission_date": sl["admission_date"].isoformat(),
            "discharge_date": sl["discharge_date"].isoformat() if sl.get("discharge_date") else None,
            "accident": bool(sl.get("accident")), "claim_type": sl["claim_type"],
            "claimed_amount": sl["claimed_amount"],
            "coverage_decision": state.derived["coverage"]["decision"],
            "payable_estimate": state.derived["coverage"]["payable_estimate"],
            "cited_clauses": list(dict.fromkeys(f["clause_id"] for f in state.derived["coverage"]["findings"])),
            "documents_received": doc.get("received", []), "documents_missing": doc.get("missing", []),
        }
        try:
            record = self.claims.submit_claim(payload)
        except ServiceUnavailableError:
            # keep everything and stay in confirmation so the user can simply retry
            return ("Sorry, the claim registration service is down right now. Your claim was NOT submitted. "
                    "Your details are kept. Say 'yes' to try again, or 'cancel'.")
        state.claim_id = record["claim_id"]
        state.awaiting_confirmation = False
        state.expected = None
        state.goal = None
        missing = doc.get("missing", [])
        lines = [f"Done. Your claim is registered. Claim ID: {record['claim_id']} (status {record['status']}).",
                 self._summary(state)]
        if missing:
            lines.append("Next step: submit the missing documents ("
                         + ", ".join(self.docs.name(d) for d in missing) + ") quoting your claim ID.")
        else:
            lines.append("Next step: the insurer will review your claim. Keep your claim ID for tracking.")
        return "\n".join(lines)

    def _claim_status(self, claim_id: str) -> str:
        try:
            c = self.claims.get_claim(claim_id)
        except RecordNotFoundError:
            return f"I couldn't find a claim with ID {claim_id}. Please check the ID."
        except ServiceUnavailableError:
            return "Sorry, the claim service isn't responding right now. Please try again shortly."
        t = self.treatments.get(c["treatment_code"], {}).get("name", c["treatment_code"])
        missing = c.get("documents_missing") or []
        doc = f"{len(missing)} document(s) still pending." if missing else "All documents received."
        return (f"Claim {c['claim_id']}: status {c['status']}. {t}, admitted {c['admission_date']}, "
                f"{fmt_money(c['claimed_amount'])} claimed under {c['policy_number']}. {doc}")

    def _answer_policy_question(self, state: DialogueState, text: str) -> str:
        plan = state.derived.get("policy", {}).get("plan")
        hits = self.retriever.search(text, plan=plan, k=2)
        if not hits:
            return ("I couldn't find a policy clause that answers that. Please rephrase, or check the full "
                    "policy wording with the insurer.")
        best = hits[0][1]
        shown = [c for c, s in hits if s >= 0.6 * best]   # show a second clause only if it's close
        scope = f"your {plan.title()} plan" if plan else "the sample policy (tell me your policy number for plan-specific rules)"
        return f"From {scope}:\n" + "\n".join(f"  {cite(c)}" for c in shown)

    @staticmethod
    def _help() -> str:
        return ("I can help you:\n"
                "  - file a health insurance claim (I'll ask for the policy number, patient, treatment, dates, "
                "claim type, amount and documents)\n"
                "  - check whether a treatment is covered, with the policy clauses cited\n"
                "  - list the documents needed and flag missing ones\n"
                "  - look up a claim by its claim ID\n"
                "  - answer questions about the policy rules\n"
                "You can correct anything at any time, e.g. 'actually the admission was on 12 Oct'. "
                "Type 'cancel' to start over.")

    def _show(self, state: DialogueState, name: str, value) -> str:
        if value is None:
            return "(none)"
        if isinstance(value, date):
            return fmt_date(value)
        if name == "treatment":
            return self.treatments[value]["name"]
        if name == "claimed_amount":
            return fmt_money(value)
        if name == "member_id" and state.derived.get("policy"):
            return next((m["name"] for m in state.derived["policy"]["members"] if m["member_id"] == value), value)
        if name == "documents":
            return f"{len(value)} document(s)"
        if name == "accident":
            return "yes" if value else "no"
        return str(value)