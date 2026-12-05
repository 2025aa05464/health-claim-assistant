"""Intent accuracy on the held-out set data/nlu_eval.json (not used for training).

Run:  python scripts/eval_nlu.py
"""
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from claim_assistant.nlu import NLU  # noqa: E402

nlu = NLU()
cases = json.loads(Path("data/nlu_eval.json").read_text())
correct, errors = 0, []
per_intent = Counter()
per_intent_ok = Counter()
for text, gold in cases:
    pred = nlu.parse(text, today=date(2026, 12, 5)).intent
    per_intent[gold] += 1
    if pred == gold:
        correct += 1
        per_intent_ok[gold] += 1
    else:
        errors.append((text, gold, pred))

print(f"Intent accuracy: {correct}/{len(cases)} = {correct / len(cases):.1%}\n")
print(f"{'intent':18} {'correct':>8}")
for intent in sorted(per_intent):
    print(f"{intent:18} {per_intent_ok[intent]:>3}/{per_intent[intent]:<3}")
if errors:
    print("\nMisclassified:")
    for text, gold, pred in errors:
        print(f"  {text!r}: expected {gold}, got {pred}")
