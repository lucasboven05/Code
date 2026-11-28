# 13 — Prop-firm challenge model (owner requirement 2026-11-28)

**Goal stated by the owner:** pass the challenge *and then remain consistently profitable on the funded account*.
**Hard constraint:** do **not** tune entry strategies to pass one historical challenge simulation; all anti-overfitting and statistical-validation requirements stay in force.
The owner's real numbers are in the git-ignored `configs/local/challenge.yaml`; this document uses generic percentages.

## 1. Rules modelled (`src/risk/challenge.py::ChallengeRules`, `configs/challenge.example.yaml`)
| Rule | Value / default | Status |
|---|---|---|
| Initial balance / current balance | owner-provided (current balance in local config) | given |
| Profit target | +8% of the initial balance (absolute level) | given |
| Overall failure level | −10% of the initial balance, equity at or below → fail | given (static assumed) |
| Maximum daily loss | 5% | given; **exact calculation unconfirmed → switches below** |
| `floor_mode` | `static` (default) · `trailing_balance` (floor follows peak realised balance, locked at the initial balance) | UNCONFIRMED |
| `daily_amount_base` | `initial_balance` (default) · `day_start_balance` · `day_start_equity` — what the 5% is a percentage of | UNCONFIRMED |
| `daily_reference` | `day_start_balance` (default) · `day_start_equity` — what today's loss is measured from | UNCONFIRMED |
| `daily_includes_floating` | true (open losses count) | UNCONFIRMED |
| `daily_reset_server_hour` | 0 = broker midnight (= 17:00 New York under A1); 1 ≈ CE(S)T midnight | UNCONFIRMED |
| `target_on` | closed balance | UNCONFIRMED |
| `min_trading_days`, `max_trading_days` | none | UNCONFIRMED (the engine keeps trading until the minimum is met; a time limit turns slow passes into failures) |
| Funded phase | same loss limits, no target, balance restarts at initial | **assumption** |
Until the firm's wording is confirmed, results must be shown under **the default and the strictest plausible variant** (`day_start_balance` amount base + `day_start_equity` reference + floating).

## 2. Intraday equity (why closed-trade P&L is not enough)
Breaches happen on *floating* equity. For every simulated trade the engine records, per base bar, the **worst-case floating P&L per lot**: longs marked at the bar **low** (bid), shorts at the **ask high** (bid high + spread, same spread settings as the simulation). On the exit bar, stop/gap/time exits are marked at the exit price (the position no longer exists afterwards); target exits keep the bar extreme (conservative). Commission is charged **from the fill** on floating equity (conservative). Positions in different assets are **summed in the same bar at their worst prices simultaneously** — an upper bound on drawdown (they will not all hit their extremes at the same instant).
Decisions at each entry only use information available then (realised balance, floating of positions opened earlier, today's reference); breaches are then detected on the full intraday curve. If a breach and the target occur in the same path the **breach wins**.

## 3. Own risk-management safeguards (switchable)
* `internal_daily_stop_pct` (default 3% of the initial balance): no new entries once today's loss reaches it — a buffer well inside the firm's 5%.
* `safeguard_distance_frac` (default 0.5): a full stop-out may consume at most half of the *remaining* distance to the floor and half of the *remaining* daily allowance → size shrinks automatically near the floor. (De-risking only; **never** an increase after losses — rule 7.)
* Intraday-flat rule (flat before 23:25 server time): mandatory for the day-block bootstrap; the engine **refuses** to run if >2% of trades span a broker-day boundary.

## 4. Arithmetic (generic example: balance 9,700 · floor 9,000 · target 10,800 · daily limit 500)
| Risk/trade | USD risked | full losses to floor | R needed for target | full losses to daily limit |
|---|---|---|---|---|
| 0.15% | 14.6 | 48 | 75 R | 34 |
| 0.25% | 24.3 | 29 | 45 R | 21 |
| 0.50% | 48.5 | 14 | 22.5 R | 10 |
| 0.75% | 72.8 | 9.6 | 15 R | 6.9 |
| 1.00% | 97.0 | 7.2 | 11.3 R | 5.1 |
Reading it: at 0.25% the target needs ~45 R of **net** profit after costs — hundreds of trades; at 1% only ~11 R but 7 consecutive full losses end the challenge. A positive but small expectancy (e.g. 0.1 R/trade) makes the *time* to pass long at low risk and the *ruin* risk high at high risk. The Monte-Carlo ladder quantifies exactly that trade-off.

## 5. Evaluation protocol (`risk_ladder`, `mc_challenge`, `evaluate_challenge_policy`)
1. **Input = out-of-sample trades only** (`walk_forward_oos`, `validation`, `holdout`). In-sample trades are refused (`ChallengeOnInSample`).
2. Risk levels **0.15 / 0.25 / 0.5 / 0.75 / 1.0 %** × commission **$5 and $10** round-turn per lot (acceptance uses $10).
3. **Double block bootstrap of whole trading days** (stationary bootstrap, Politis–White block length clipped 5–40; empty days kept so time-to-pass is honest): *outer* layer = bootstrap replicas of the observed OOS history (captures uncertainty from the finite OOS sample), *inner* layer = simulated challenge paths from each replica. Defaults: 250-day horizon, 20×100 paths per cell.
4. **Outputs:** P(pass), P(fail: overall floor), P(fail: daily limit), P(time limit), P(unfinished); P(pass) 5th–95th percentile across outer replicas (**the lower bound is what we rank on**); days-to-pass median/quartiles/p90; expected capped time; max-drawdown distribution (median, p95); worst margin to the floor (5th pct, USD); share of the daily limit used (p95, P(>50%)); median trades taken; final-balance quantiles.
5. **Funded phase:** `funded_survival` (no target, balance restarts at initial): P(survive the horizon), final-balance distribution, same breach rates.
6. **Ranking across strategies** (`rank_by_challenge`): only strategies classified PROMISING BUT UNVALIDATED or better by `classify()` (REJECTED / RESEARCH ONLY / unclassified are never ranked); sort by the **lower bound of P(pass)** (not the point estimate), then lower P(fail), then speed; conservative commission case.

## 6. Anti-overfitting rules specific to the challenge objective
* The challenge metric chooses a **risk policy** (position-size level, safeguards) for strategies that **already** passed the pre-registered validation gates; it is **not** a fitness function for entry parameters. Entry parameters are frozen before any challenge evaluation of that strategy.
* Each challenge evaluation is **registered before it runs** (`candidate="challenge:<strategy>"`, family `challenge…`) and counts as a trial; failures are logged; validation-segment looks are limited as before.
* Synthetic data: refused in research segments; the demo results are infrastructure illustrations only.
* Comparing many strategies on P(pass) is itself a selection: the report must state how many were compared, and the finalist is judged by the lower bound; a strategy that passes only at one risk level or only under one daily-loss interpretation is not robust.
* A passing historical *single path* (`historical_challenge`) is descriptive only — never a go decision.

## 7. Verification evidence (infrastructure, not strategy)
23 tests in `tests/test_challenge.py`: hand-built scenarios for every rule (floating breach although the trade later wins; daily limit on floating equity and its daily reset; the three daily-amount variants; two assets' floating losses adding in one bar; internal daily stop; distance-to-floor safeguard; minimum trading days; trailing vs static floor; breach beats target; commission inside floating equity; day-boundary refusal), the **exact gambler's-ruin formula** as an independent check of the first-passage logic (fair coin 0.556, 45% win rate 0.037, within ±0.07), reproducibility, monotonic behaviour of risk/costs, the OOS-only/registry/synthetic guards and the ranking rule. 9 challenge-specific mutants (e.g. floating ignored, target beats breach, safeguard off, commission ignored in floating equity) are all killed by the tests.

## 8. Limitations (be sceptical)
* **Firm rules unconfirmed** (see §1): daily-loss definition, trailing vs static, reset time, equity vs balance target, minimum days, time limit, consistency/news/lot rules, funded-phase rules. Results can change materially — confirm with the firm's rules page.
* The worst-price-at-the-same-time assumption across assets overstates drawdown (conservative); realised-equity sizing and bar-level (M1/M5) extremes ignore sub-bar paths, spread spikes at news and weekend gaps.
* The bootstrap assumes the OOS period is representative; a regime change (the main real risk) is not in the probabilities. With few OOS trades the outer 5–95% band will be wide — treat a narrow point estimate as suspicious.
* Time-to-pass is conditional on the strategy's stationary behaviour; trade frequency per day matters as much as expectancy.
* No strategy has been evaluated yet, so **there is no pass probability for the owner's real challenge**; everything produced so far uses synthetic trades. That number cannot exist until broker data, a validated strategy and the frozen validation framework exist (Phase 3+).


## 9. Update 2026-11-28 — superseded by the FundingPips-specific layer
The firm is FundingPips (2-Step Standard, 5% daily). Verified rules, their provenance and the open items are in **`research/14`**; the multi-phase engine is `src/risk/evaluation.py` (`run_evaluation`, `mc_evaluation`, `policy_ladder`, `evaluate_evaluation_policy`) on top of the one-phase engine in `src/risk/challenge.py`. What changed relative to §1–§8:
* Daily limit = 5% of the **higher of balance and equity at the start of the platform day** (not a fixed amount); touching a limit is a breach; the overall floor is static; target on closed balance with no open positions; 3 trading days (definition switchable); 30 calendar days of inactivity; Master single-trade loss ≤ 3%.
* The daily reset follows the platform clock with real seasonal schedules (`EET_USDST` default, `EET_EUDST`, `CET_EUDST`); overnight and weekend positions are allowed and their floating P&L is carried over the (forward-filled) paths — `mc_*` still refuses overnight trades unless `allow_overnight=True`.
* Phases are simulated on **one continuing chronological path**; four probabilities are reported separately.
* The default internal daily stop is **1.0%** (was 3%): see `research/15` §3. The risk ladder is capped at 1.0%.
* Commissions: published $5/$5/$0 primary, $10/$10/$5 stress. The earlier "unconfirmed" table rows for the firm's rules are replaced by the ledger in research/14.
Everything in §6 (anti-overfitting) still applies unchanged, and there is still **no pass probability** because no validated strategy and no broker data exist.
