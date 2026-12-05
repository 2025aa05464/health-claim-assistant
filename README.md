# Health Insurance Claim Assistant (Group 154)

Conversational AI (S1-26_AIMLCZG521) – Assignment 1, Phase I.

A task-oriented conversational assistant for health insurance customers. It collects the
**policy number and treatment details** in natural language, **checks coverage against sample
policy clauses and cites the clause IDs**, **flags missing documents**, and registers a
**mock claim only after the user confirms**, reporting the real claim ID written by the mock service.

All data is synthetic. No real credentials, personal data or external services are used.

| | |
|---|---|
| Report (PDF) | `<add link>` |
| Microsoft Stream video | `<add link>` |
| Phase I tag | `assignment-1` |

---

## What it can do

| Brief requirement | How it is implemented |
|---|---|
| Understand the goal, extract several details from one message | `nlu.py`: Naive Bayes intent classifier + regex/dictionary slot extraction (policy no., dates, amounts, treatment, relation, claim type, accident, documents) |
| Track state across turns ("make it Friday instead") | `state.py`: dialogue state with `expected` slot and `last_date_slot`; sessions saved as JSON |
| Ask and validate | `dialogue.py`: targeted questions; policy number validated by lookup; patient matched against insured members; date rules |
| Apply corrections and re-check | `state.py` dependency table clears coverage/document results; `dialogue.py` recomputes and asks for confirmation again |
| Mock services: lookup + write, confirm first, report the real result | `services.py`: `PolicyService.get_policy`, `ClaimService.get_claim` (lookups), `ClaimService.submit_claim` (write) |
| Coverage against policy clauses with citations | `coverage.py` (rule engine, every finding tied to a clause ID) + `retrieval.py` (BM25 over clauses for free-form questions) |
| Flag missing documents | `documents.py`: required list by claim type, care type, treatment and accident |
| Handle failures | invalid / unknown policy, service outage, lapsed policy, ambiguous or uninsured patient, invalid dates, out-of-scope and medical-advice requests, failed submission with retry |
| Close with an actionable outcome | review summary → confirmation → claim ID + next steps (missing documents) |

## Architecture

```mermaid
flowchart LR
    U[User] -->|text| IF["Interface<br/>cli.py / api.py (FastAPI) / web page"]
    IF -->|"handle(state, text)"| DM["Dialogue manager<br/>dialogue.py"]
    DM <-->|load / save| ST[("Dialogue state<br/>state.py → data/runtime/sessions/*.json")]
    DM -->|"parse(text, expected)"| NLU["NLU<br/>nlu.py<br/>intent + slots"]
    DM -->|policy questions| RET["Clause retrieval<br/>retrieval.py (BM25)"]
    DM -->|claim details| COV["Coverage engine<br/>coverage.py (rules + citations)"]
    DM -->|claim type, treatment| DOC["Document checker<br/>documents.py"]
    DM -->|lookup / submit| SVC["Mock services<br/>services.py"]
    NLU --- D1[("intents.json<br/>treatments.json<br/>document_rules.json")]
    RET --- D2[("policy_clauses.json")]
    COV --- D2
    SVC --- D3[("policies.json")]
    SVC --> D4[("data/runtime/claims.json")]
```

One turn: **NLU** (intent + slots, using the slot the bot asked for as context) → **global intents**
(cancel/help/out-of-scope) → **side questions** (policy question via retrieval, claim status) →
**apply and validate slots** (corrections reported as "Updated X from A to B") → **next action**
(coverage check, next question, summary and confirmation, or submit).

## Setup (GitHub Codespaces or any machine with Python 3.10+)

```bash
python -m pip install -r requirements.txt
```

No API keys are needed. `.env.example` lists optional environment variables (`CLAIM_STORE_PATH`, `SESSION_DIR`, `MOCK_FAILURE_MODE`).

## Run

**Command-line chat**
```bash
python -m claim_assistant.cli --today 2026-12-05        # fixed date = reproducible demo
python -m claim_assistant.cli                           # real date
```
Inside the chat: `/state` shows the dialogue state, `/reset` clears it, `/quit` exits.

**HTTP API + web chat page**
```bash
uvicorn claim_assistant.api:app --port 8000
```
Open `/` for the chat page or `/docs` for Swagger. In Codespaces use the **PORTS** tab.

**Demo a service outage**
```bash
MOCK_FAILURE_MODE=submit python -m claim_assistant.cli --session outage --today 2026-12-05
```

## Test and evaluate

```bash
python -m pytest -q                  # 117 automated tests
python scripts/run_scenarios.py      # 11 scripted conversations -> transcripts/*.md + RESULTS.md
python scripts/eval_nlu.py           # intent accuracy on a held-out set
python scripts/eval_retrieval.py     # clause retrieval hit@1, hit@3, MRR
```

Results at tag `assignment-1` (fixed date 2026-12-05):

| Measure | Result |
|---|---|
| Automated tests | 117 passed |
| Scripted scenarios (6 use cases + 5 negative/edge) | 11 / 11 passed |
| Intent accuracy, held-out set (32 utterances) | 96.9 % (31/32) |
| Clause retrieval, 16 questions | hit@1 75.0 %, hit@3 87.5 %, MRR 0.826 |

## Sample policies (synthetic)

| Policy | Holder / plan | Used to demonstrate |
|---|---|---|
| HIP-2024-100001 | Asha Verma, Silver, since Apr 2024 | happy path, cataract sub-limit |
| HIP-2025-100002 | Rohan Mehta, Gold family (Rohan, Priya, Kabir), since Sep 2025 | patient ambiguity, 24-month waiting period, pre-existing disease |
| HIP-2023-100003 | Suresh Iyer, Silver, **lapsed** | policy not in force |
| HIP-2022-100004 | Meena Pillai, Gold, born 1961 | senior co-pay, pre-existing heart disease past waiting period |
| HIP-2024-999999 | test record | simulated policy-service outage |

## Repository layout and ownership

| Path | Purpose | Owner |
|---|---|---|
| `data/policies.json`, `policy_clauses.json`, `treatments.json`, `document_rules.json` | synthetic data and rules | M4 |
| `claim_assistant/services.py` | mock policy and claim services | M4 |
| `claim_assistant/nlu.py`, `data/intents.json`, `data/nlu_eval.json`, `scripts/eval_nlu.py` | NLU | M1 |
| `claim_assistant/retrieval.py`, `claim_assistant/coverage.py`, `scripts/eval_retrieval.py` | retrieval and coverage | M3 |
| `claim_assistant/documents.py` | document checklist | `<update>` |
| `claim_assistant/state.py`, `claim_assistant/dialogue.py` | dialogue state and manager | M2 |
| `claim_assistant/cli.py`, `claim_assistant/api.py` | interfaces | M4 |
| `data/scenarios.json`, `scripts/run_scenarios.py`, `transcripts/` | scenario tests and transcripts | M1 |
| `tests/` | pytest suite (each member tests their own module) | all |

`<Replace M1–M4 with names and registration numbers.>`

## Known limitations (Phase I)

- Rule-based NLU: phrasing far from the training examples or synonym lists can be missed (see the defects log in the report).
- BM25 matches words, not meaning (retrieval hit@1 75 %); for example, "diabetes before I bought the policy" doesn't find the pre-existing-disease clause first.
- Fixed synthetic policy wording and treatment catalogue; no free-text treatments outside the catalogue.
- Dates are day-first (Indian format); a year-less date is taken as the most recent past occurrence.
- Payable amounts are estimates from sample rules, not an adjudication.
- Scenario UC6 depends on UC1 (shared claim store, run in order).

## Phase II (planned, not implemented here)

Embedding or hybrid retrieval, an LLM layer for paraphrasing and fallback understanding (kept behind the
rule engine so coverage stays cited), multi-agent planning, security hardening (authentication, PII handling,
prompt-injection tests), AgentOps (logging, tracing, metrics dashboard) and governance.

## AI assistance

Parts of the code, tests and documentation were drafted with an AI assistant (Claude) and then reviewed, run,
modified and committed by the team members listed above, each of whom can explain and reproduce their module.
