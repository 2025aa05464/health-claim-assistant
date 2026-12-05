"""Natural-language understanding: intent classification + slot extraction.

Owner: Member 1 (NLU).

parse(text, expected=None, today=None) returns an NLUResult with:
    intent        - what the user wants (file_claim, check_coverage, confirm, ...)
    confidence    - classifier probability for that intent (0..1)
    slots         - every detail found in the message (several at once is fine)
    is_correction - True when the user is changing an earlier answer

Design:
  * A small Multinomial Naive Bayes classifier, trained at start-up on the
    synthetic examples in data/intents.json (pure Python, no ML library).
  * High-precision rules run first for short yes/no replies and claim IDs,
    where a statistical model would be unreliable on 1-2 word inputs.
  * Slots come from regular expressions and dictionary (synonym) matching
    against the same data files the back-end uses, so the NLU never
    recognises a treatment or document that the system cannot handle.
  * `expected` is the slot the assistant just asked for. It lets a bare
    answer such as "45000" or "Friday" be read as that slot.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from claim_assistant.services import load_json

# ---------------------------------------------------------------- patterns
POLICY_RE = re.compile(r"\bHIP[\s-]?(\d{4})[\s-]?(\d{6})\b", re.I)
CLAIM_ID_RE = re.compile(r"\bCLM[\s-]?(\d{4})[\s-]?(\d{6})\b", re.I)
# "policy number 12345" -> something that looks like a policy number but is invalid
POLICY_LIKE_RE = re.compile(r"\bpolicy(?:\s+(?:no\.?|number|num|#))?\s*(?:is\s*)?[:#]?\s*([A-Z0-9-]{4,})\b", re.I)

YES_RE = re.compile(r"^(yes|yeah|yep|yup|y|ok|okay|sure|correct|confirm|confirmed|go ahead|proceed|"
                    r"submit|please submit|haan|ha|right|that's right|looks good)\b[\w\s,.!]{0,25}$", re.I)
NO_RE = re.compile(r"^(no|nope|n|nah|not now|don't|do not|wait|hold on|nahi)[.! ]*$", re.I)
GREET_RE = re.compile(r"^(hi|hello|hey|hii+|namaste|good (morning|afternoon|evening))\b[\w\s!,.]{0,20}$", re.I)
CANCEL_RE = re.compile(r"^(cancel|stop|reset|abort|start over|forget it)\b|\b(cancel (the|my|this) claim|start over)\b", re.I)
BYE_RE = re.compile(r"^(thanks|thank you|thx|bye|goodbye|see you)\b[\w\s,.!]{0,20}$", re.I)
# Safety rule: the assistant never gives medical advice; such requests are out of scope.
MEDICAL_ADVICE_RE = re.compile(r"\b(medicine|tablet|dose|diagnos\w*|symptoms?|cure|should i (get|go for|have) (the|a|an)? ?"
                               r"(surgery|operation|treatment)|is my .* serious)\b", re.I)
DOMAIN_RE = re.compile(r"\b(claim\w*|polic\w*|cover\w*|insur\w*|hospital\w*|document\w*|papers?|bill\w*|"
                       r"reimburs\w*|cashless|admit\w*|discharg\w*|co-?pay\w*|waiting|limit|premium|treatment|"
                       r"surgery|operation|fir|report|proof|status|exclu\w*|ambulance)\b", re.I)
HELP_RE = re.compile(r"^(help|menu|options)[.!? ]*$|\bwhat can you do\b", re.I)
CORRECTION_RE = re.compile(r"\b(actually|sorry|correction|i meant|change|instead|make it|wrong|mistake|"
                           r"update|not\s+\w+\s+but)\b", re.I)

MONTHS = {m: i for i, names in enumerate(
    [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",),
     ("jun", "june"), ("jul", "july"), ("aug", "august"), ("sep", "sept", "september"),
     ("oct", "october"), ("nov", "november"), ("dec", "december")], start=1) for m in names}
MONTH_RX = "|".join(sorted(MONTHS, key=len, reverse=True))
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

DATE_PATTERNS = [
    ("ymd", re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")),
    ("dmy", re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b")),
    ("d_mon", re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MONTH_RX})\b,?\s*(\d{{4}})?", re.I)),
    ("mon_d", re.compile(rf"\b({MONTH_RX})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b,?\s*(\d{{4}})?", re.I)),
    ("rel", re.compile(r"\b(today|yesterday|day before yesterday|(\d{1,2})\s+days?\s+ago)\b", re.I)),
    ("wday", re.compile(rf"\b(?:last|on|this|past)?\s*({'|'.join(WEEKDAYS)})\b", re.I)),
]
ADMIT_CUE = re.compile(r"\b(admit\w*|admission|hospitali[sz]\w*|from|since)\b", re.I)
DISCHARGE_CUE = re.compile(r"\b(discharg\w*|till|until|released|came home)\b", re.I)

NUM = r"(\d[\d,]*(?:\.\d+)?)"
AMOUNT_PATTERNS = [
    re.compile(rf"(?:rs\.?|inr|₹)\s*{NUM}\s*(lakhs?|lacs?|k|thousand)?", re.I),
    re.compile(rf"\b{NUM}\s*(lakhs?|lacs?|k|thousand|rupees|rs)\b", re.I),
    re.compile(rf"\b(?:amount|bill|cost|charges?|spent|paid|total|claim(?:ing)?(?:\s+for)?)\b\D{{0,15}}?{NUM}", re.I),
]
MULTIPLIER = {"lakh": 100000, "lakhs": 100000, "lac": 100000, "lacs": 100000, "k": 1000, "thousand": 1000}

FRACTURE_RE = re.compile(r"\b(broke|broken|fractured?|cracked)\s+(?:(?:my|his|her|their|the|a|an)\s+)?"
                         r"(?:left\s+|right\s+)?(arm|leg|wrist|ankle|hip|bone|collarbone|elbow|finger|foot|hand)\b", re.I)

RELATIONS = [
    (r"\b(my\s+)?(wife|husband|spouse)\b", "spouse"),
    (r"\b(my\s+)?son\b", "son"),
    (r"\b(my\s+)?daughter\b", "daughter"),
    (r"\b(myself|self|me|i was|i am|i had|i got|mine)\b", "self"),
]
NEGATION_RE = re.compile(r"\b(not|don't|dont|do not|no|missing|lost|without|haven't|havent|yet to|didn't)\b", re.I)
DOC_CUE_RE = re.compile(r"\b(have|has|got|attached|upload|uploaded|submitted|with me|documents?|papers?|missing|lost)\b", re.I)
EXCEPT_RE = re.compile(r"\b(except|apart from|other than|but not|besides)\b", re.I)
CLAUSE_SPLIT_RE = re.compile(r"\bbut\b|\bexcept\b|\bhowever\b|[;.]|,\s*(?=(?:not|no|don't|dont)\b)|\band\s+(?=(?:not|no)\b)", re.I)


# ---------------------------------------------------------------- result
@dataclass
class NLUResult:
    text: str
    intent: str
    confidence: float
    slots: dict = field(default_factory=dict)
    is_correction: bool = False


# ---------------------------------------------------------------- classifier
def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]  # unigrams + bigrams


class NaiveBayesIntentClassifier:
    """Multinomial Naive Bayes with Laplace (add-one) smoothing."""

    def __init__(self, examples: dict[str, list[str]]):
        self.labels = list(examples)
        self.word_counts: dict[str, Counter] = defaultdict(Counter)
        self.total_words: Counter = Counter()
        self.vocab: set[str] = set()
        n_docs = sum(len(v) for v in examples.values())
        self.log_prior = {}
        for label, sentences in examples.items():
            self.log_prior[label] = math.log(len(sentences) / n_docs)
            for s in sentences:
                toks = tokenize(s)
                self.word_counts[label].update(toks)
                self.total_words[label] += len(toks)
                self.vocab.update(toks)

    def predict(self, text: str) -> tuple[str, float, dict[str, float]]:
        toks = [t for t in tokenize(text) if t in self.vocab]  # unseen words carry no evidence
        v = len(self.vocab)
        scores = {}
        for label in self.labels:
            s = self.log_prior[label]
            for t in toks:
                s += math.log((self.word_counts[label][t] + 1) / (self.total_words[label] + v))
            scores[label] = s
        # softmax over log-scores -> probabilities
        m = max(scores.values())
        exp = {k: math.exp(s - m) for k, s in scores.items()}
        z = sum(exp.values())
        probs = {k: e / z for k, e in exp.items()}
        best = max(probs, key=probs.get)
        if not toks:  # nothing recognisable at all
            return "unknown", 0.0, probs
        return best, probs[best], probs


# ---------------------------------------------------------------- helpers
def _mask(text: str, start: int, end: int) -> str:
    """Blank out a span (same length) so later patterns don't re-read it."""
    return text[:start] + " " * (end - start) + text[end:]


def _year(y: str | None, month: int, day: int, today: date) -> int:
    if y:
        y = int(y)
        return y + 2000 if y < 100 else y
    # No year given: take the most recent past occurrence of that day.
    guess = today.year
    try:
        if date(guess, month, day) > today:
            guess -= 1
    except ValueError:
        pass
    return guess


def _to_amount(num: str, unit: str | None) -> int | None:
    try:
        value = float(num.replace(",", ""))
    except ValueError:
        return None
    if unit:
        value *= MULTIPLIER.get(unit.lower(), 1)
    return int(round(value))


class SynonymMatcher:
    """Longest-match dictionary lookup with word boundaries."""

    def __init__(self, mapping: dict[str, list[str]]):
        pairs = [(syn.lower(), code) for code, syns in mapping.items() for syn in syns]
        pairs.sort(key=lambda p: len(p[0]), reverse=True)  # longest first: "final bill" before "bill"
        self.patterns = [(re.compile(rf"\b{re.escape(s)}\b"), code) for s, code in pairs]

    def find_all(self, text: str) -> list[str]:
        text = text.lower()
        found = []
        for rx, code in self.patterns:
            m = rx.search(text)
            if m:
                text = _mask(text, m.start(), m.end())
                if code not in found:
                    found.append(code)
        return found


# ---------------------------------------------------------------- main NLU
class NLU:
    def __init__(self):
        self.classifier = NaiveBayesIntentClassifier(load_json("intents.json"))
        treatments = load_json("treatments.json")
        self.treatment_matcher = SynonymMatcher({t["code"]: t["synonyms"] for t in treatments})
        docs = load_json("document_rules.json")["documents"]
        self.document_matcher = SynonymMatcher({k: v["synonyms"] for k, v in docs.items()})

    # ---------- public
    def parse(self, text: str, expected: str | None = None, today: date | None = None) -> NLUResult:
        today = today or date.today()
        raw = text.strip()
        slots: dict = {}
        work = raw  # copy we mask as spans get consumed

        # 1) identifiers first (so their digits aren't read as dates/amounts)
        if m := POLICY_RE.search(work):
            slots["policy_number"] = f"HIP-{m.group(1)}-{m.group(2)}"
            work = _mask(work, m.start(), m.end())
        elif (m := POLICY_LIKE_RE.search(work)) and any(c.isdigit() for c in m.group(1)):
            slots["policy_number_invalid"] = m.group(1)
            work = _mask(work, m.start(1), m.end(1))
        if m := CLAIM_ID_RE.search(work):
            slots["claim_id"] = f"CLM-{m.group(1)}-{m.group(2)}"
            work = _mask(work, m.start(), m.end())

        # 2) dates, then amounts (amount patterns must not see date digits)
        work = self._extract_dates(work, slots, expected, today)
        self._extract_amount(work, slots, expected)

        # 3) dictionary slots
        if treatments := self.treatment_matcher.find_all(work):
            slots["treatment"] = self._pick_treatment(work, treatments)
        elif FRACTURE_RE.search(work):            # "he broke his arm", "she fractured her wrist"
            slots["treatment"] = "FRACTURE"
        if re.search(r"\bcashless\b", work, re.I):
            slots["claim_type"] = "cashless"
        elif re.search(r"reimburs|paid (it )?(myself|from my pocket|out of pocket)|paid the (hospital|bill)", work, re.I):
            slots["claim_type"] = "reimbursement"
        if re.search(r"\b(not|no|wasn't|wasnt|isn't|wasn't an)\s+(an?\s+)?accident", work, re.I):
            slots["accident"] = False
        elif re.search(r"\b(accident|fell|fall|injur\w*|road traffic)\b", work, re.I):
            slots["accident"] = True
        for pattern, rel in RELATIONS:
            if rel == "self" and expected != "member" and not re.search(
                    r"\b(for myself|patient is (me|myself)|i am the patient|i was the patient|my own)\b", work, re.I):
                continue  # "I paid myself" is not about the patient; only read 'self' when it's clear
            if re.search(pattern, work, re.I):
                slots["relation"] = rel
                break
        if expected == "documents" and re.match(r"^\s*(i have )?(all|all of them|everything|all documents)\b", work, re.I) \
                and not EXCEPT_RE.search(work):
            slots["documents_all"] = True          # short reply to "which documents do you have?"
        elif expected == "documents" and re.match(r"^\s*(none|nothing|none of them)\b", work, re.I):
            slots["documents_none"] = True
        elif expected == "documents" or DOC_CUE_RE.search(work):
            self._extract_documents(work, slots)

        # 4) intent
        intent, conf = self._intent(raw, slots, expected)
        is_corr = (bool(CORRECTION_RE.search(raw)) or bool(re.match(r"^(no|nope|nah)\b", raw, re.I) and slots)) \
            and intent not in ("cancel", "out_of_scope")
        return NLUResult(raw, intent, round(conf, 3), slots, is_corr)

    # ---------- treatment choice
    def _pick_treatment(self, work: str, codes: list[str]) -> str:
        """'it was dengue, not cataract' -> DENGUE. Drop treatments that are negated."""
        if len(codes) == 1:
            return codes[0]
        low = work.lower()
        kept = []
        for code in codes:
            negated = False
            for rx, c in self.treatment_matcher.patterns:
                if c != code:
                    continue
                m = rx.search(low)
                if m and re.search(r"\b(not|no|instead of|rather than)\s+(?:\w+\s+){0,2}$", low[:m.start()]):
                    negated = True
                    break
            if not negated:
                kept.append(code)
        return (kept or codes)[0]

    # ---------- intent
    def _intent(self, raw: str, slots: dict, expected: str | None) -> tuple[str, float]:
        if YES_RE.match(raw):
            return "confirm", 1.0
        if NO_RE.match(raw):
            return "deny", 1.0
        if re.match(r"^(no|nope|nah)\b", raw, re.I):
            # "no, change the date" -> deny ; "no, it was 12 Oct" -> new info (a correction)
            return ("provide_info", 1.0) if slots else ("deny", 1.0)
        if BYE_RE.match(raw) and not slots:
            return "goodbye", 1.0
        if MEDICAL_ADVICE_RE.search(raw) and not slots.keys() - {"treatment", "date"}:
            return "out_of_scope", 1.0
        if "claim_id" in slots:
            return "claim_status", 1.0
        if CANCEL_RE.search(raw):
            return "cancel", 1.0
        if GREET_RE.match(raw) and not slots:
            return "greet", 1.0
        if HELP_RE.search(raw):
            return "help", 1.0
        intent, conf, _ = self.classifier.predict(raw)
        # Nothing from our domain at all -> out of scope (e.g. "order pizza").
        if not slots and not DOMAIN_RE.search(raw) and (intent == "unknown" or conf < 0.6) and expected is None:
            return "out_of_scope", conf
        has_task_slots = any(k in slots for k in (
            "policy_number", "policy_number_invalid", "treatment", "admission_date",
            "discharge_date", "date", "claimed_amount", "claim_type", "relation",
            "documents_have", "documents_missing", "documents_all", "documents_none", "accident"))
        # A question that names a treatment and asks about cover is a coverage check.
        if "treatment" in slots and re.search(r"\b(cover\w*|included|pay for)\b", raw, re.I) and "?" in raw + "?" \
                and re.match(r"^(is|are|does|do|will|would|can|am)\b", raw, re.I):
            return "check_coverage", max(conf, 0.8)
        # A statement carrying details ("my policy no is HIP-...") gives info; it isn't a question.
        is_question = "?" in raw or re.match(r"^(what|which|how|is|are|does|do|will|can|when|why|am)\b", raw, re.I)
        if has_task_slots and not is_question and intent in ("check_coverage", "policy_question"):
            return "provide_info", max(conf, 0.5)
        # Low-confidence or chit-chat guesses on a message full of details = user is giving info.
        if has_task_slots and (conf < 0.5 or intent in ("greet", "help", "goodbye", "unknown")):
            return "provide_info", max(conf, 0.5)
        # Out-of-scope wins if the only "detail" is a stray date ("weather today").
        if intent == "out_of_scope" and set(slots) <= {"date"}:
            return intent, conf
        if has_task_slots and intent == "out_of_scope":
            return "provide_info", 0.5
        # We asked a question and got a reply we can't classify (e.g. a member's name).
        if expected is not None and intent == "unknown":
            return "provide_info", 0.5
        if intent != "unknown" and conf < 0.35 and expected is None:
            return "unknown", conf
        return intent, conf

    # ---------- dates
    def _extract_dates(self, work: str, slots: dict, expected: str | None, today: date) -> str:
        original = work  # keep the unmasked text to read cue words around each date
        found: list[tuple[int, date]] = []
        for kind, rx in DATE_PATTERNS:
            for m in rx.finditer(work):
                d = self._to_date(kind, m, today)
                if d:
                    found.append((m.start(), d))
                    work = _mask(work, m.start(), m.end())
        found.sort()
        if not found:
            return work
        if len(found) >= 2:  # "from 3 Nov to 6 Nov"
            slots["admission_date"], slots["discharge_date"] = found[0][1], found[1][1]
            return work
        pos, d = found[0]
        before = original[max(0, pos - 30):pos]
        role = self._closest_cue(before)
        if role:
            slots[role] = d
        elif expected in ("admission_date", "discharge_date") and not CORRECTION_RE.search(original):
            slots[expected] = d   # a correction ("make it Friday instead") is left for the dialogue manager
        else:
            slots["date"] = d  # role unknown: the dialogue manager decides
        return work

    @staticmethod
    def _closest_cue(before: str) -> str | None:
        """Which cue word sits nearest (last) before the date: admitted... or discharged...?"""
        best, best_end = None, -1
        for role, rx in (("admission_date", ADMIT_CUE), ("discharge_date", DISCHARGE_CUE)):
            for m in rx.finditer(before):
                if m.end() > best_end:
                    best, best_end = role, m.end()
        return best

    @staticmethod
    def _to_date(kind: str, m: re.Match, today: date) -> date | None:
        try:
            if kind == "ymd":
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if kind == "dmy":  # Indian convention: day first
                d, mo = int(m.group(1)), int(m.group(2))
                return date(_year(m.group(3), mo, d, today), mo, d)
            if kind == "d_mon":
                d, mo = int(m.group(1)), MONTHS[m.group(2).lower()]
                return date(_year(m.group(3), mo, d, today), mo, d)
            if kind == "mon_d":
                mo, d = MONTHS[m.group(1).lower()], int(m.group(2))
                return date(_year(m.group(3), mo, d, today), mo, d)
            if kind == "rel":
                word = m.group(1).lower()
                if word == "today":
                    return today
                if word == "yesterday":
                    return today - timedelta(days=1)
                if word == "day before yesterday":
                    return today - timedelta(days=2)
                return today - timedelta(days=int(m.group(2)))
            if kind == "wday":  # most recent such weekday (today counts)
                target = WEEKDAYS.index(m.group(1).lower())
                return today - timedelta(days=(today.weekday() - target) % 7)
        except (ValueError, KeyError):
            return None
        return None

    # ---------- amount
    @staticmethod
    def _extract_amount(work: str, slots: dict, expected: str | None) -> None:
        for rx in AMOUNT_PATTERNS:
            if m := rx.search(work):
                unit = m.group(2) if rx.groups >= 2 else None
                value = _to_amount(m.group(1), unit)
                if value and value >= 100:
                    slots["claimed_amount"] = value
                    return
        if expected == "claimed_amount" and (m := re.search(NUM, work)):
            value = _to_amount(m.group(1), None)
            if value:
                slots["claimed_amount"] = value

    # ---------- documents
    def _extract_documents(self, work: str, slots: dict) -> None:
        if re.search(r"\b(all (the )?(documents|papers)|everything|all of them)\b", work, re.I):
            if m := EXCEPT_RE.search(work):          # "everything except the FIR"
                slots["documents_all"] = True
                if missing := self.document_matcher.find_all(work[m.end():]):
                    slots["documents_missing"] = missing
                return
            if not NEGATION_RE.search(work):
                slots["documents_all"] = True
                return
        have, missing = [], []
        for clause in CLAUSE_SPLIT_RE.split(work):
            if not clause or not clause.strip():
                continue
            codes = self.document_matcher.find_all(clause)
            (missing if NEGATION_RE.search(clause) else have).extend(codes)
        if have:
            slots["documents_have"] = have
        if missing:
            slots["documents_missing"] = missing
        if not have and not missing and re.search(r"\b(none|nothing|no documents)\b", work, re.I):
            slots["documents_none"] = True
