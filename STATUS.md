# STATUS

**As of:** 2026-11-28 · **Branch:** `claude/apex-quant-system-nhxjvs` · **Phase 2: internally complete** (A1–A15 and A18 pass; A16 Windows CI and A17 broker data are external) → Phase 3 is **blocked on the owner's broker export**.

## One-paragraph truth
No strategy has been evaluated on market data, **no edge has been found or claimed, and there is no pass probability for the owner's challenge** — nothing can produce one until broker data, a validated strategy and the frozen validation lock exist. What exists is a tested research lab: bid/ask execution simulator, look-ahead detection, experiment registry, validation gates, statistics, portfolio and **prop-challenge engine**, plus the MT5 exporter. Every claim about the lab is backed by tests that were themselves attacked (28 deliberate code mutants, all killed). Details: `reports/phase2_report.md`, `reports/phase2_acceptance.md`.

## Newest (this turn): prop-challenge constraints
Engine in `src/risk/challenge.py` (methodology: `research/13_prop_challenge.md`): intraday worst-case floating equity, overall floor + daily-loss limit (all unconfirmed details are switches), own safeguards, risk ladder **0.15/0.25/0.5/0.75/1.0%** × commission **$5/$10**, double block-bootstrap of out-of-sample trading days → P(pass), P(fail), time-to-pass, drawdown distribution, funded-phase survival; ranking by the **lower bound** of P(pass). Guarded: OOS trades only, registered before running, never tunes entries.

## Blockers / needed from the owner (in priority order)
1. **Run the MT5 exporter on a Windows PC** (`docs/BEGINNER_MT5_EXPORT_GUIDE.md`; zip sent in chat) → `check`, `test`, then `full`; send the two `share_safe` folders. *Everything in Phase 3 starts here.*
2. **The prop firm's exact rules** (see `research/13` §1): how the 5% daily loss is calculated (amount base, reference, floating?, reset time), static vs trailing 10% floor, target on balance or equity, minimum trading days, time limit, funded-account rules, any lot/news/consistency restrictions. Until confirmed I report default **and** strict variants.
3. Commission: charged once or on entry and exit? (NDX100 amount too). Until then $5 **and** $10 are modelled; acceptance uses $10.
4. The exact TradingView symbol(s) you chart (feed-parity design; Phase 6).
5. Optional: confirm your broker allows the analysis to run on its price data in this cloud session; otherwise analysis runs on your PC (D-016).

## Pending external checks
* **A16:** GitHub Actions (Windows + Linux × Python 3.12/3.13) — verified only after the push; the lab has never been run on Windows by me.
* **A17:** broker data, partition dates, freeze lock.

## Known limitations (full list in `reports/phase2_report.md` §6)
Exporter untested on a real terminal; M1 `spread` field semantics unknown; slippage/latency models are simple; out-of-band look-ahead cannot be detected by data mutation; challenge engine's simultaneous-worst-price assumption is conservative and firm rules are unconfirmed; candidates H, D, E2, C, B, A, matched placebo and all Pine code do not exist yet.

## Next actions (when data arrive)
`research/12_phase3_plan.md`: ingest + QC → spread model → freeze validation lock → X0/X1 diagnostics → implement and evaluate candidates under the registry/gates → challenge layer for survivors. Meanwhile (no data needed) I can implement candidates H, D, E2, C, B, A with known-answer tests and the leakage gate, and the matched placebo.
