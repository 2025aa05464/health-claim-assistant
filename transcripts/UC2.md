# UC2 – Family policy: one message with several details, waiting-period rejection, user correction

- **Type:** use case
- **Goal:** File a claim for the spouse; correct the wrongly stated treatment
- **Prior context:** New conversation. HIP-2025-100002 is a Gold family policy (Rohan, Priya, Kabir) that started on 1 Sep 2025.
- **Expected system action:** Lookup; patient resolved from 'my wife'; coverage NOT COVERED (GEN-2.2, 24-month waiting); correction re-runs coverage -> COVERED; documents; submit
- **Success condition:** Treatment updated from cataract to dengue, coverage re-checked to COVERED, claim registered with missing documents listed
- **Run date (fixed):** 2026-12-05
- **Result:** PASS (claim CLM-2026-000002)

## Transcript

**Turn 1 – User:** I need to file a claim for my wife's cataract surgery. Policy HIP-2025-100002

```text
Found policy HIP-2025-100002: Gold plan, holder Rohan Mehta.
Patient: Priya Mehta.
Noted: treatment Cataract surgery.
On what date was the patient admitted?
```
_check: ok (expects: Gold plan, Patient: Priya Mehta, admitted)_

**Turn 2 – User:** She was admitted on 3 Nov

```text
Noted: admission date 03 Nov 2026.
Coverage check for Cataract surgery (Gold plan): NOT COVERED
  - [GEN-2.2] Cataract surgery has a 24-month waiting period; the policy had 14 months of cover on the admission date.
Because of this I can't register the claim as it stands. If any detail is wrong (for example the admission date or the treatment), tell me the correct value and I'll check again. Otherwise type 'cancel'.
```
_check: ok (expects: NOT COVERED, [GEN-2.2], 24-month waiting period)_

**Turn 3 – User:** sorry, it was dengue not cataract

```text
Updated the treatment from Cataract surgery to Dengue treatment.
Re-checking coverage with the new details.
Coverage check for Dengue treatment (Gold plan): COVERED
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
And what was the discharge date?
```
_check: ok (expects: Updated the treatment from Cataract surgery to Dengue treatment, COVERED, discharge date)_

**Turn 4 – User:** discharged on 6 Nov

```text
Noted: discharge date 06 Nov 2026.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: cashless)_

**Turn 5 – User:** cashless

```text
Noted: claim type cashless.
Coverage check for Dengue treatment (Gold plan): COVERED
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
  - [GEN-6.1] Cashless claims need pre-authorisation at a network hospital.
What is the total bill amount you are claiming?
```
_check: ok (expects: [GEN-6.1], total bill amount)_

**Turn 6 – User:** the bill was Rs 1.2 lakh

```text
Noted: claimed amount Rs 120,000.
For this claim the insurer needs these documents [GEN-6.2]:
  - Pre-authorisation form from the hospital
  - Insurer health card / e-card
  - Photo ID of the patient
  - Discharge summary
  - Final hospital bill with break-up
Which of these do you have? You can say 'all', or e.g. 'the bill and discharge summary but not the FIR'.
```
_check: ok (expects: Rs 120,000, Which of these do you have)_

**Turn 7 – User:** I have the health card, photo id and final bill but not the discharge summary

```text
Missing documents [GEN-6.2]. The claim can be registered, but it won't be processed until these are submitted:
  - Pre-authorisation form from the hospital
  - Discharge summary
Please review your claim:
  Policy       : HIP-2025-100002 (Gold, holder Rohan Mehta)
  Patient      : Priya Mehta (spouse)
  Treatment    : Dengue treatment
  Admitted     : 03 Nov 2026, discharged 06 Nov 2026
  Claim type   : cashless
  Amount       : Rs 120,000
  Coverage     : COVERED, estimated payable Rs 120,000 [GEN-1.1, GEN-6.1]
  Documents    : 2 missing
Shall I register this claim? (yes/no)
```
_check: ok (expects: Missing documents, Discharge summary, Shall I register)_

**Turn 8 – User:** yes

```text
Done. Your claim is registered. Claim ID: CLM-2026-000002 (status REGISTERED).
Please review your claim:
  Policy       : HIP-2025-100002 (Gold, holder Rohan Mehta)
  Patient      : Priya Mehta (spouse)
  Treatment    : Dengue treatment
  Admitted     : 03 Nov 2026, discharged 06 Nov 2026
  Claim type   : cashless
  Amount       : Rs 120,000
  Coverage     : COVERED, estimated payable Rs 120,000 [GEN-1.1, GEN-6.1]
  Documents    : 2 missing
Next step: submit the missing documents (Pre-authorisation form from the hospital, Discharge summary) quoting your claim ID.
```
_check: ok (expects: Claim ID: CLM-, submit the missing documents)_
