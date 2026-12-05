# UC1 – Reimbursement claim, step by step (happy path, multi-turn)

- **Type:** use case
- **Goal:** Register a reimbursement claim for an appendectomy
- **Prior context:** New conversation. Policy HIP-2024-100001 (Silver, single member Asha Verma, active since 2024).
- **Expected system action:** PolicyService lookup; coverage engine (GEN-1.1); document checklist (GEN-6.2); confirm; ClaimService.submit_claim
- **Success condition:** Claim CLM-... registered with status REGISTERED, amount Rs 85,000, decision COVERED
- **Run date (fixed):** 2026-12-05
- **Result:** PASS (claim CLM-2026-000001)

## Transcript

**Turn 1 – User:** Hi

```text
Hello! I'm the health insurance claim assistant. I can file a claim, check whether a treatment is covered under your policy (with the policy clauses), tell you which documents you need, and look up a claim's status. What would you like to do?
```
_check: ok (expects: claim assistant)_

**Turn 2 – User:** I want to file a claim for my appendix surgery

```text
Noted: treatment Appendectomy.
What is your policy number? (format HIP-YYYY-NNNNNN, e.g. HIP-2024-100001)
```
_check: ok (expects: policy number)_

**Turn 3 – User:** HIP-2024-100001

```text
Found policy HIP-2024-100001: Silver plan, holder Asha Verma.
On what date was the patient admitted?
```
_check: ok (expects: Found policy, admitted)_

**Turn 4 – User:** admitted on 20 Nov

```text
Noted: admission date 20 Nov 2026.
Coverage check for Appendectomy (Silver plan): COVERED
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
And what was the discharge date?
```
_check: ok (expects: COVERED, [GEN-1.1], discharge date)_

**Turn 5 – User:** discharged on 23 Nov

```text
Noted: discharge date 23 Nov 2026.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: cashless, reimbursement)_

**Turn 6 – User:** reimbursement

```text
Noted: claim type reimbursement.
What is the total bill amount you are claiming?
```
_check: ok (expects: total bill amount)_

**Turn 7 – User:** 85000

```text
Noted: claimed amount Rs 85,000.
For this claim the insurer needs these documents [GEN-6.2]:
  - Signed claim form
  - Photo ID of the patient
  - Discharge summary
  - Final hospital bill with break-up
  - Payment receipts
  - Investigation / lab reports
  - Cancelled cheque for bank transfer
Which of these do you have? You can say 'all', or e.g. 'the bill and discharge summary but not the FIR'.
```
_check: ok (expects: [GEN-6.2], Which of these do you have)_

**Turn 8 – User:** all

```text
Documents: all required documents are available [GEN-6.2].
Please review your claim:
  Policy       : HIP-2024-100001 (Silver, holder Asha Verma)
  Patient      : Asha Verma (self)
  Treatment    : Appendectomy
  Admitted     : 20 Nov 2026, discharged 23 Nov 2026
  Claim type   : reimbursement
  Amount       : Rs 85,000
  Coverage     : COVERED, estimated payable Rs 85,000 [GEN-1.1]
  Documents    : complete
Shall I register this claim? (yes/no)
```
_check: ok (expects: Please review your claim, Shall I register this claim?)_

**Turn 9 – User:** yes

```text
Done. Your claim is registered. Claim ID: CLM-2026-000001 (status REGISTERED).
Please review your claim:
  Policy       : HIP-2024-100001 (Silver, holder Asha Verma)
  Patient      : Asha Verma (self)
  Treatment    : Appendectomy
  Admitted     : 20 Nov 2026, discharged 23 Nov 2026
  Claim type   : reimbursement
  Amount       : Rs 85,000
  Coverage     : COVERED, estimated payable Rs 85,000 [GEN-1.1]
  Documents    : complete
Next step: the insurer will review your claim. Keep your claim ID for tracking.
```
_check: ok (expects: Claim ID: CLM-, REGISTERED)_
