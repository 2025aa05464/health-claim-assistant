"""Run every scripted scenario from data/scenarios.json as a test (Member 1).

Uses the same runner as scripts/run_scenarios.py, but writes no transcript files.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("run_scenarios", ROOT / "scripts" / "run_scenarios.py")
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

SCENARIOS = json.loads((ROOT / "data" / "scenarios.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    # one shared store, scenarios run in file order (UC6 looks up the claim made by UC1)
    return tmp_path_factory.mktemp("claims") / "claims.json"


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(scenario, store):
    result = runner.run_scenario(scenario, store)
    assert result["failures"] == [], result["failures"]


def test_at_least_five_use_cases_and_two_negative():
    types = [s["type"] for s in SCENARIOS]
    assert types.count("use case") >= 5
    assert types.count("negative") + types.count("edge") >= 2
