# UC4 – Follow-up correction 'make it Friday instead' and a change after the summary

- **Type:** use case
- **Goal:** Correct the admission date by reference, then change the amount at the confirmation step
- **Prior context:** New conversation. HIP-2024-100001 (Silver since Apr 2024). Today is Sat 5 Dec 2026.
- **Expected system action:** Relative dates resolved against today; correction applied to the date given last; amount change cancels pending confirmation; re-confirm; submit
- **Success condition:** Admission date changed 30 Nov -> 04 Dec; stored claim has amount Rs 2,10,000 (the corrected value)
- **Run date (fixed):** 2026-12-05
- **Result:** PASS (claim CLM-2026-000003)

## Transcript

**Turn 1 – User:** claim for my knee replacement, policy HIP-2024-100001

```text
Found policy HIP-2024-100001: Silver plan, holder Asha Verma.
Noted: treatment Knee replacement.
On what date was the patient admitted?
```
_check: ok (expects: Knee replacement, admitted)_

**Turn 2 – User:** admitted on Monday

```text
Noted: admission date 30 Nov 2026.
Coverage check for Knee replacement (Silver plan): COVERED
  - [GEN-2.2] The 24-month waiting period for knee replacement is complete (31 months).
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
And what was the discharge date?
```
_check: ok (expects: 30 Nov 2026, [GEN-2.2], discharge date)_

**Turn 3 – User:** make it Friday instead

```text
Updated the admission date from 30 Nov 2026 to 04 Dec 2026.
Re-checking coverage with the new details.
Coverage check for Knee replacement (Silver plan): COVERED
  - [GEN-2.2] The 24-month waiting period for knee replacement is complete (32 months).
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
And what was the discharge date?
```
_check: ok (expects: Updated the admission date from 30 Nov 2026 to 04 Dec 2026, discharge date)_

**Turn 4 – User:** discharged today

```text
Noted: discharge date 05 Dec 2026.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: cashless)_

**Turn 5 – User:** I paid myself, want reimbursement

```text
Noted: claim type reimbursement.
What is the total bill amount you are claiming?
```
_check: ok (expects: total bill amount)_

**Turn 6 – User:** 2 lakh

```text
Noted: claimed amount Rs 200,000.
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
_check: ok (expects: Which of these do you have)_

**Turn 7 – User:** all

```text
Documents: all required documents are available [GEN-6.2].
Please review your claim:
  Policy       : HIP-2024-100001 (Silver, holder Asha Verma)
  Patient      : Asha Verma (self)
  Treatment    : Knee replacement
  Admitted     : 04 Dec 2026, discharged 05 Dec 2026
  Claim type   : reimbursement
  Amount       : Rs 200,000
  Coverage     : COVERED, estimated payable Rs 200,000 [GEN-2.2, GEN-1.1]
  Documents    : complete
Shall I register this claim? (yes/no)
```
_check: ok (expects: Shall I register this claim?)_

**Turn 8 – User:** no, the amount is 2.1 lakh

```text
Updated the claimed amount from Rs 200,000 to Rs 210,000.
Re-checking coverage with the new details.
Coverage check for Knee replacement (Silver plan): COVERED
  - [GEN-2.2] The 24-month waiting period for knee replacement is complete (32 months).
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
  Estimated payable: Rs 210,000 of Rs 210,000 claimed (final amount is decided by the insurer).
Documents: all required documents are available [GEN-6.2].
Please review your claim:
  Policy       : HIP-2024-100001 (Silver, holder Asha Verma)
  Patient      : Asha Verma (self)
  Treatment    : Knee replacement
  Admitted     : 04 Dec 2026, discharged 05 Dec 2026
  Claim type   : reimbursement
  Amount       : Rs 210,000
  Coverage     : COVERED, estimated payable Rs 210,000 [GEN-2.2, GEN-1.1]
  Documents    : complete
Shall I register this claim? (yes/no)
```
_check: ok (expects: Updated the claimed amount from Rs 200,000 to Rs 210,000, Shall I register this claim?)_

**Turn 9 – User:** yes

```text
Done. Your claim is registered. Claim ID: CLM-2026-000003 (status REGISTERED).
Please review your claim:
  Policy       : HIP-2024-100001 (Silver, holder Asha Verma)
  Patient      : Asha Verma (self)
  Treatment    : Knee replacement
  Admitted     : 04 Dec 2026, discharged 05 Dec 2026
  Claim type   : reimbursement
  Amount       : Rs 210,000
  Coverage     : COVERED, estimated payable Rs 210,000 [GEN-2.2, GEN-1.1]
  Documents    : complete
Next step: the insurer will review your claim. Keep your claim ID for tracking.
```
_check: ok (expects: Claim ID: CLM-)_
