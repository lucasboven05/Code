"""Failure-mode matrix: every scenario's assertions run, and the committed matrix document equals what the scenarios produce."""
from pathlib import Path

import pytest
import live_scenarios as L

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("fn", L.SCENARIOS, ids=lambda f: f.__name__)
def test_scenario_assertions_hold(fn):
    r = fn()
    assert r["id"].startswith("S") and r["next_state"] and r["objects"] is not None


def test_committed_matrix_is_in_sync_with_the_scenarios():
    assert (ROOT / "reports" / "live_failure_mode_matrix.md").read_text(encoding="utf-8") == L.render(L.rows())
