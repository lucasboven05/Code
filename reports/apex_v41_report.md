# APEX V4.1 — final stability patch (EXPERIMENTAL / UNVALIDATED)

## Actual offline results (this session)
* Python tests outside `tests/test_pine.py`: **494 passed**.
* `tests/test_pine.py` excluding the long parse: **30 passed**; offline Pine parse of both generated scripts (`-k parse_and_pass`): **2 passed** (313 s).
* Static lint (incl. new block-scope and undefined-identifier rules): **no findings** on both scripts.
* NOT run: the full acceptance runner (`tools/run_phase2_acceptance.py`), mutation re-run.
* **NOT compiled in TradingView.** Offline parse, static lint, Python tests and a TradingView compile are four different things; compile status is UNKNOWN until the owner confirms.

## Changes
1. `pfDec` moved to the common scope (shared source); lint rules `scope_errors`, `undefined_identifiers` + regression tests.
2. Approval needs a successful current-price plan; hard breach outranks stale/reset (incomplete stays UNVERIFIED); no size text unless ELIGIBLE; frozen size reset per setup; net R:R uses the sizing entry.
3. No new opportunity / arming / tracker while market closed, stale or unsupported; observed-position management continues.
4. Tracker only for the selected sole opportunity; unselected triggers permanently non-presentable; gap-aware observed stop exit price.
5. Ledger: gross, exit time, caps + dropped counter, duplicate guard, closed-trade drawdown label, equity plots (Data Window), `log.info` export, `tools/ledger_cli.py --pine-ledger`; hand-calculated gap / zero-trade / duplicate tests.
6. `research/21` §1 corrected (nested requests allowed in Pine v6; limits listed); nothing implemented.
7. Feature freeze (D-091); decisions D-091..D-095.

## Unverified
Pine string-length limit versus the 12,000-character cap; assumed weekly market schedule; behaviour of nested requests with the engine's state; all real-time behaviour (needs TradingView paper observation).

## Next milestone
Owner compiles both files in TradingView and reports errors; then real-time paper observation. No features until then.
