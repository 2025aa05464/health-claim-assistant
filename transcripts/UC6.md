# UC6 – Look up the status of a registered claim; ask for required documents

- **Type:** use case
- **Goal:** Check the claim registered in UC1 and the document list for a cashless cataract claim
- **Prior context:** New conversation; the claim registered by UC1 earlier in this run ({claim:UC1} is replaced by its real ID).
- **Expected system action:** ClaimService.get_claim lookup; document checklist without a policy
- **Success condition:** Status REGISTERED reported from the store; document list includes the lens invoice
- **Run date (fixed):** 2026-12-05
- **Result:** PASS

## Transcript

**Turn 1 – User:** what is the status of CLM-2026-000001?

```text
Claim CLM-2026-000001: status REGISTERED. Appendectomy, admitted 2026-11-20, Rs 85,000 claimed under HIP-2024-100001. All documents received.
```
_check: ok (expects: status REGISTERED, Appendectomy)_

**Turn 2 – User:** what documents do I need?

```text
What treatment or procedure was it for? (e.g. appendix surgery, cataract, fracture, dengue)
```
_check: ok (expects: treatment)_

**Turn 3 – User:** cataract

```text
Noted: treatment Cataract surgery.
Is this a cashless claim (the hospital bills the insurer) or reimbursement (you paid and want the money back)?
```
_check: ok (expects: cashless)_

**Turn 4 – User:** cashless

```text
Noted: claim type cashless.
Documents required for a cashless claim for Cataract surgery [GEN-6.2]:
  - Pre-authorisation form from the hospital
  - Insurer health card / e-card
  - Photo ID of the patient
  - Discharge summary
  - Final hospital bill with break-up
  - Intra-ocular lens invoice / sticker
Anything else? I can also file the claim for you.
```
_check: ok (expects: Pre-authorisation form, Intra-ocular lens invoice)_
