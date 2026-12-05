# Health Insurance Claim Assistant (Group 154)

Conversational AI, Assignment 1 (Phase I): a task-oriented assistant that collects a
policy number and treatment details, checks coverage against sample policy clauses
(with clause citations), flags missing documents, and registers a mock claim after
the user confirms.

> Work in progress. Setup and run commands are filled in as each module lands.

## Quick start (GitHub Codespaces)

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

## Repository layout

```
claim_assistant/   source code (one module per team member)
data/              synthetic policies, clauses, treatments, document rules
tests/             pytest tests
scripts/           helper scripts (scenario runner)
docs/              diagrams and report assets
```

All data is synthetic. No real credentials or personal data are used.
