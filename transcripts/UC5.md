# UC5 – Accident claim for a child: ambiguous patient, accident question, missing FIR flagged

- **Type:** use case
- **Goal:** File a fracture claim for the son and learn which documents are missing
- **Prior context:** New conversation. HIP-2025-100002 family policy; user first names a relation that is not insured.
- **Expected system action:** Ask who the patient is; reject 'daughter' (not insured); resolve 'Kabir'; ask accident (fracture); document rules add FIR/MLC (GEN-6.2); submit
- **Success condition:** Patient = Kabir Mehta, accident = yes, FIR/MLC listed as missing, claim registered
- **Run date (fixed):** 2026-12-05
- **Result:** PASS (claim CLM-2026-000004)

## Transcript

**Turn 1 – User:** file a claim, policy HIP-2025-100002

```text
Found policy HIP-2025-100002: Gold plan, holder Rohan Mehta.
This policy covers Rohan Mehta (self), Priya Mehta (spouse), Kabir Mehta (son). Who was the patient?
```
_check: ok (expects: Who was the patient?)_

**Turn 2 – User:** my daughter

```text
There's no insured daughter on this policy. Insured members: Rohan Mehta, Priya Mehta, Kabir Mehta.
This policy covers Rohan Mehta (self), Priya Mehta (spouse), Kabir Mehta (son). Who was the patient?
```
_check: ok (expects: no insured daughter)_

**Turn 3 – User:** Kabir

```text
Patient: Kabir Mehta.
What treatment or procedure was it for? (e.g. appendix surgery, cataract, fracture, dengue)
```
_check: ok (expects: Patient: Kabir Mehta, treatment)_

**Turn 4 – User:** he broke his arm, admitted on 1 Dec

```text
Noted: treatment Fracture treatment, admission date 01 Dec 2026.
And what was the discharge date?
```
_check: ok (expects: Fracture treatment, discharge date)_

**Turn 5 – User:** discharged on 3 Dec

```text
Noted: discharge date 03 Dec 2026.
Was this treatment needed because of an accident? (yes/no)
```
_check: ok (expects: accident)_

**Turn 6 – User:** yes

```text
Noted: accident yes.
Coverage check for Fracture treatment (Gold plan): COVERED
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: COVERED, cashless)_

**Turn 7 – User:** reimbursement

```text
Noted: claim type reimbursement.
What is the total bill amount you are claiming?
```
_check: ok (expects: total bill amount)_

**Turn 8 – User:** 45k

```text
Noted: claimed amount Rs 45,000.
For this claim the insurer needs these documents [GEN-6.2]:
  - Signed claim form
  - Photo ID of the patient
  - Discharge summary
  - Final hospital bill with break-up
  - Payment receipts
  - Investigation / lab reports
  - Cancelled cheque for bank transfer
  - FIR or medico-legal certificate (accident)
Which of these do you have? You can say 'all', or e.g. 'the bill and discharge summary but not the FIR'.
```
_check: ok (expects: FIR or medico-legal certificate)_

**Turn 9 – User:** I have everything except the FIR

```text
Missing documents [GEN-6.2]. The claim can be registered, but it won't be processed until these are submitted:
  - FIR or medico-legal certificate (accident)
Please review your claim:
  Policy       : HIP-2025-100002 (Gold, holder Rohan Mehta)
  Patient      : Kabir Mehta (son)
  Treatment    : Fracture treatment (accident)
  Admitted     : 01 Dec 2026, discharged 03 Dec 2026
  Claim type   : reimbursement
  Amount       : Rs 45,000
  Coverage     : COVERED, estimated payable Rs 45,000 [GEN-1.1]
  Documents    : 1 missing
Shall I register this claim? (yes/no)
```
_check: ok (expects: Missing documents, FIR or medico-legal certificate, Shall I register)_

**Turn 10 – User:** yes

```text
Done. Your claim is registered. Claim ID: CLM-2026-000004 (status REGISTERED).
Please review your claim:
  Policy       : HIP-2025-100002 (Gold, holder Rohan Mehta)
  Patient      : Kabir Mehta (son)
  Treatment    : Fracture treatment (accident)
  Admitted     : 01 Dec 2026, discharged 03 Dec 2026
  Claim type   : reimbursement
  Amount       : Rs 45,000
  Coverage     : COVERED, estimated payable Rs 45,000 [GEN-1.1]
  Documents    : 1 missing
Next step: submit the missing documents (FIR or medico-legal certificate (accident)) quoting your claim ID.
```
_check: ok (expects: Claim ID: CLM-, FIR)_
