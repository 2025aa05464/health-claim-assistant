"""Run the scripted scenarios in data/scenarios.json and save transcripts.

Owner: Member 1 (scenario runner / evaluation).

For every scenario this script:
  * starts a fresh conversation with a FIXED date (2026-12-05) so results are reproducible,
  * sends each user message to the real DialogueManager,
  * checks that each reply contains the expected phrases (and not the forbidden ones),
  * checks the final effect in the mock claim store (was a claim really written?),
  * writes a Markdown transcript to transcripts/<ID>.md,
and finally prints a pass/fail table and writes transcripts/RESULTS.md.

All scenarios share one temporary claim store, in order, so UC6 can look up
the claim registered by UC1 (written as {claim:UC1} in scenarios.json, so it
works whatever year the IDs carry). The real data/runtime store is never touched.

Run:  python scripts/run_scenarios.py            (exit code 1 if any scenario fails)
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from claim_assistant.dialogue import DialogueManager  # noqa: E402
from claim_assistant.services import ClaimService, PolicyService  # noqa: E402
from claim_assistant.state import DialogueState  # noqa: E402

TODAY = date(2026, 12, 5)


CLAIM_IDS: dict[str, str] = {}   # scenario id -> claim id it registered (for "{claim:UC1}")


def fill(text: str) -> str:
    """Replace {claim:UC1} with the real claim ID registered by UC1 in this run."""
    for sid, cid in CLAIM_IDS.items():
        text = text.replace("{claim:" + sid + "}", cid)
    return text


def run_scenario(sc: dict, store_path: Path) -> dict:
    claims = ClaimService(store_path=store_path, failure_mode=sc.get("claim_failure_mode", "none"))
    dm = DialogueManager(PolicyService(failure_mode="none"), claims, today=TODAY)
    state = DialogueState(session_id=sc["id"])
    turns, failures = [], []
    before = len(json.loads(store_path.read_text())) if store_path.exists() else 0

    for i, t in enumerate(sc["turns"], 1):
        if "set_failure_mode" in t:
            claims.failure_mode = t["set_failure_mode"]
        user = fill(t["user"])
        reply = dm.handle(state, user)
        missing = [e for e in t.get("expect", []) if e.lower() not in reply.lower()]
        forbidden = [e for e in t.get("expect_not", []) if e.lower() in reply.lower()]
        ok = not missing and not forbidden
        if not ok:
            failures.append(f"turn {i}: missing {missing} forbidden {forbidden}")
        turns.append({"user": user, "bot": reply, "ok": ok, "expect": t.get("expect", [])})

    # final-effect checks against the mock back-end, not just the text
    fin = sc.get("final", {})
    after = len(json.loads(store_path.read_text())) if store_path.exists() else 0
    registered = after > before
    if "claim_registered" in fin and registered != fin["claim_registered"]:
        failures.append(f"claim_registered expected {fin['claim_registered']}, got {registered}")
    if registered and state.claim_id:
        rec = claims.get_claim(state.claim_id)
        for key in ("claimed_amount", "coverage_decision", "treatment_code", "member_id", "accident"):
            if key in fin and rec.get(key) != fin[key]:
                failures.append(f"stored {key} = {rec.get(key)!r}, expected {fin[key]!r}")
    if state.claim_id:
        CLAIM_IDS[sc["id"]] = state.claim_id
    if "slot_absent" in fin and fin["slot_absent"] in state.slots:
        failures.append(f"slot {fin['slot_absent']} should not be set")
    return {"scenario": sc, "turns": turns, "failures": failures, "claim_id": state.claim_id}


def write_transcript(res: dict, folder: Path) -> None:
    sc = res["scenario"]
    lines = [f"# {sc['id']} – {sc['title']}", "",
             f"- **Type:** {sc['type']}", f"- **Goal:** {sc['goal']}",
             f"- **Prior context:** {sc['prior_context']}",
             f"- **Expected system action:** {sc['expected_action']}",
             f"- **Success condition:** {sc['success_condition']}",
             f"- **Run date (fixed):** {TODAY.isoformat()}",
             f"- **Result:** {'PASS' if not res['failures'] else 'FAIL'}"
             + (f" (claim {res['claim_id']})" if res["claim_id"] else ""), "", "## Transcript", ""]
    for i, t in enumerate(res["turns"], 1):
        lines += [f"**Turn {i} – User:** {t['user']}", "", "```text", t["bot"], "```",
                  f"_check: {'ok' if t['ok'] else 'FAILED'} (expects: {', '.join(t['expect'])})_", ""]
    if res["failures"]:
        lines += ["## Failures", ""] + [f"- {f}" for f in res["failures"]]
    (folder / f"{sc['id']}.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    scenarios = json.loads((ROOT / "data" / "scenarios.json").read_text(encoding="utf-8"))
    out = ROOT / "transcripts"
    out.mkdir(exist_ok=True)
    store = Path(tempfile.mkdtemp()) / "claims.json"
    results = [run_scenario(sc, store) for sc in scenarios]
    for r in results:
        write_transcript(r, out)

    rows = ["| ID | Type | Scenario | Turns | Result |", "|---|---|---|---|---|"]
    for r in results:
        sc = r["scenario"]
        rows.append(f"| {sc['id']} | {sc['type']} | {sc['title']} | {len(r['turns'])} | "
                    f"{'PASS' if not r['failures'] else 'FAIL'} |")
    passed = sum(not r["failures"] for r in results)
    summary = f"{passed}/{len(results)} scenarios passed (fixed date {TODAY.isoformat()})"
    (out / "RESULTS.md").write_text("# Scenario results\n\n" + summary + "\n\n" + "\n".join(rows) + "\n",
                                    encoding="utf-8")
    print("\n".join(rows))
    print("\n" + summary)
    for r in results:
        for f in r["failures"]:
            print(f"  {r['scenario']['id']}: {f}")
    print(f"Transcripts written to {out}/")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
