# Scenario results

11/11 scenarios passed (fixed date 2026-12-05)

| ID | Type | Scenario | Turns | Result |
|---|---|---|---|---|
| UC1 | use case | Reimbursement claim, step by step (happy path, multi-turn) | 9 | PASS |
| UC2 | use case | Family policy: one message with several details, waiting-period rejection, user correction | 8 | PASS |
| UC3 | use case | Coverage check with citations, a policy question on the side, then file the claim | 7 | PASS |
| UC4 | use case | Follow-up correction 'make it Friday instead' and a change after the summary | 9 | PASS |
| UC5 | use case | Accident claim for a child: ambiguous patient, accident question, missing FIR flagged | 10 | PASS |
| UC6 | use case | Look up the status of a registered claim; ask for required documents | 4 | PASS |
| N1 | negative | Invalid, unknown and unreachable policy numbers | 4 | PASS |
| N2 | negative | Lapsed policy: claim must not be registered | 3 | PASS |
| N3 | edge | Out-of-scope request, medical-advice request and gibberish mid-task | 4 | PASS |
| N4 | negative | Claim service down at submission, then retry | 4 | PASS |
| N5 | edge | Impossible dates: future admission and discharge before admission | 5 | PASS |
