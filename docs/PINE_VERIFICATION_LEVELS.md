# What "checked" means for the APEX Pine scripts — four different levels (never confuse them)

| Level | Tool | What it can catch | What it CANNOT catch | Status of the current scripts |
|---|---|---|---|---|
| 1. Offline **syntax parse** | `pynescript` (via `tests/test_pine.py`, `tools/check_pine.py`) | malformed syntax, unbalanced blocks | **everything the Pine compiler checks with its type system**: field defaults, types, qualifiers (simple/series), argument counts, built-in signatures, scope rules | PASSES (this is *not* compilation) |
| 2. **Static lint / compiler-rule heuristics** | `tools/check_pine.py` (`compiler_rule_errors`, `lint`) | classes of errors found so far: UDT field defaults that are not plain literals (**CE10132**), built-in call arity (e.g. `str.pos`), shadowing of built-in series, risky negative array indices, table rows outside a table, `request.security` count, `varip`/`alert` outside the ledger, non-repainting rules | anything not yet turned into a rule; real type checking | PASSES (heuristic: a rule exists only for errors already seen or foreseen) |
| 3. **Python reference tests** | `tests/test_live_*.py`, drift tests in `tests/test_pine.py` | logic of the state machine / ledger / risk maths / performance ledger, and that the Pine *text* mirrors the Python constants | whether the Pine code compiles or behaves the same at runtime | PASS (the Pine text is only drift-checked, never executed) |
| 4. **TradingView compile + real-time observation** | **only the owner**, in the Pine Editor / on a chart | everything | - | **UNVERIFIED** until the owner reports it |

**Incident that motivated level 2:** V3 compiled offline (levels 1–3 green) but TradingView refused it: `CE10132: Cannot use "ST_MANAGE" as the default value of a type's field` (`int st = ST_MANAGE` in `type PV`). The rule "UDT field defaults must be plain literals (not even `-1`)" is now enforced by the lint and by a regression test that reproduces the exact declaration.

Known TradingView-only risks the heuristics cannot see (check first if a compile error appears): implicit int/float/bool conversions in `if`/ternary conditions, qualifier mismatches (a `series` value passed where `simple`/`const` is required), tuple-return functions, `varip` semantics, method calls on collections inside functions, execution time (40 s) and object limits at runtime.
