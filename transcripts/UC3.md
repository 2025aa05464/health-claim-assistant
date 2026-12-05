# UC3 – Coverage check with citations, a policy question on the side, then file the claim

- **Type:** use case
- **Goal:** Find out whether angioplasty is covered for a 65-year-old with declared heart disease
- **Prior context:** New conversation. HIP-2022-100004 (Gold, Meena Pillai, born 1961, declared heart disease and hypertension).
- **Expected system action:** Lookup; coverage engine (GLD-2.3 PED waiting complete, GEN-1.1, GLD-5.1 co-pay); BM25 retrieval for the side question; switch goal to file_claim
- **Success condition:** Bot cites GLD-2.3 and GLD-5.1, answers the co-pay question from GLD-5.1, keeps the task, estimates Rs 270,000 payable on Rs 3 lakh
- **Run date (fixed):** 2026-12-05
- **Result:** PASS

## Transcript

**Turn 1 – User:** Is angioplasty covered? My policy is HIP-2022-100004

```text
Found policy HIP-2022-100004: Gold plan, holder Meena Pillai.
Noted: treatment Angioplasty.
On what date was the patient admitted?
```
_check: ok (expects: Found policy, admitted)_

**Turn 2 – User:** 10 Oct

```text
Noted: admission date 10 Oct 2026.
Coverage check for Angioplasty (Gold plan): COVERED
  - [GLD-2.3] Related pre-existing condition (heart disease, hypertension) is past its 24-month waiting period.
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
  - [GLD-5.1] The patient was 65 on admission, so a 10% co-payment applies.
Would you like me to file a claim for this? (yes/no)
```
_check: ok (expects: COVERED, [GLD-2.3], [GLD-5.1], 10% co-payment, file a claim)_

**Turn 3 – User:** what is the co-pay for senior citizens?

```text
From your Gold plan:
  [GLD-5.1] Senior co-payment (Gold): If the insured member is 60 years or older on the date of admission, the insured bears 10 percent of every admissible claim.
Would you like me to file a claim for this? (yes/no)
```
_check: ok (expects: [GLD-5.1], 10 percent, file a claim)_

**Turn 4 – User:** yes

```text
Okay, let's file the claim. I'll keep the details you already gave.
And what was the discharge date?
```
_check: ok (expects: file the claim, discharge date)_

**Turn 5 – User:** discharged on 14 Oct

```text
Noted: discharge date 14 Oct 2026.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: cashless)_

**Turn 6 – User:** cashless

```text
Noted: claim type cashless.
Coverage check for Angioplasty (Gold plan): COVERED
  - [GLD-2.3] Related pre-existing condition (heart disease, hypertension) is past its 24-month waiting period.
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
  - [GLD-5.1] The patient was 65 on admission, so a 10% co-payment applies.
  - [GEN-6.1] Cashless claims need pre-authorisation at a network hospital.
What is the total bill amount you are claiming?
```
_check: ok (expects: total bill amount)_

**Turn 7 – User:** Rs 3 lakh

```text
Noted: claimed amount Rs 300,000.
Coverage check for Angioplasty (Gold plan): PARTIALLY COVERED
  - [GLD-2.3] Related pre-existing condition (heart disease, hypertension) is past its 24-month waiting period.
  - [GEN-1.1] In-patient hospitalisation (24 hours or more) is covered up to the available sum insured.
  - [GLD-5.1] The patient was 65 on admission, so a 10% co-payment applies.
  - [GEN-6.1] Cashless claims need pre-authorisation at a network hospital.
  Estimated payable: Rs 270,000 of Rs 300,000 claimed (final amount is decided by the insurer).
For this claim the insurer needs these documents [GEN-6.2]:
  - Pre-authorisation form from the hospital
  - Insurer health card / e-card
  - Photo ID of the patient
  - Discharge summary
  - Final hospital bill with break-up
Which of these do you have? You can say 'all', or e.g. 'the bill and discharge summary but not the FIR'.
```
_check: ok (expects: PARTIALLY COVERED, Rs 270,000)_
