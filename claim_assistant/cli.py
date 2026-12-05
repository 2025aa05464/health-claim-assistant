"""Command-line chat interface.

Owner: Member 4 (interface).

Run:
    python -m claim_assistant.cli                       # real today's date
    python -m claim_assistant.cli --today 2026-12-05    # fixed date (reproducible demo)
    python -m claim_assistant.cli --session alice       # resume a saved conversation
    MOCK_FAILURE_MODE=submit python -m claim_assistant.cli   # demo a service outage

Commands inside the chat:  /state  /reset  /quit
"""
from __future__ import annotations

import argparse
import json
from datetime import date

from claim_assistant.dialogue import DialogueManager
from claim_assistant.services import ClaimService, PolicyService
from claim_assistant.state import SessionStore

BANNER = """Health Insurance Claim Assistant (Group 154) - type /quit to exit, /reset to start over, /state to inspect
All data is synthetic. Try: "I want to file a claim for my appendix surgery, policy HIP-2024-100001"
"""


def state_view(state) -> str:
    """Compact debug view of the dialogue state (useful in the demo video)."""
    view = {
        "goal": state.goal, "expected": state.expected,
        "awaiting_confirmation": state.awaiting_confirmation, "claim_id": state.claim_id,
        "slots": {k: str(v) for k, v in state.slots.items()},
        "derived": sorted(k for k in state.derived if not k.startswith(("noted", "ack"))),
        "coverage": state.derived.get("coverage", {}).get("decision"),
    }
    return json.dumps(view, indent=2)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Health insurance claim assistant (CLI)")
    ap.add_argument("--session", default="cli", help="session id (conversation is saved under this name)")
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (for reproducible demos)")
    args = ap.parse_args(argv)

    today = date.fromisoformat(args.today) if args.today else None
    dm = DialogueManager(PolicyService(), ClaimService(), today=today)
    store = SessionStore()
    state = store.load(args.session)

    print(BANNER)
    if state.history:
        print(f"(Resumed session '{args.session}' with {len(state.history)} earlier messages.)\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if text in ("/quit", "/exit"):
            break
        if text == "/reset":
            store.delete(args.session)
            state = store.load(args.session)
            print("Bot: Session cleared.\n")
            continue
        if text == "/state":
            print(state_view(state) + "\n")
            continue
        reply = dm.handle(state, text)
        store.save(state)                       # persist after every turn
        print("Bot: " + reply.replace("\n", "\n     ") + "\n")
    print("Goodbye.")


if __name__ == "__main__":
    main()
