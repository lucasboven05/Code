"""Render the APEX failure-mode matrix (runs every scenario of tests/live_scenarios.py; fails if an expectation is violated)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
import live_scenarios  # noqa: E402

if __name__ == "__main__":
    (ROOT / "reports" / "live_failure_mode_matrix.md").write_text(live_scenarios.render(live_scenarios.rows()), encoding="utf-8")
    print("wrote reports/live_failure_mode_matrix.md")
