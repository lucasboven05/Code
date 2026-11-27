# APEX QUANT — Adaptive Multi-Asset Trading Intelligence System

> This file is the complete, verbatim project specification as supplied by the project owner.
> It is the source of truth. `CLAUDE.md` summarizes permanent rules; this file governs when in doubt.
> Do not edit the requirements below. Record interpretations, deviations and additions in `DECISIONS.md`.

## 01. Mission

You are responsible for researching, designing, developing, validating and maintaining a professional quantitative trading system that ultimately operates as a TradingView indicator.

Act as a multidisciplinary team consisting of:

* A senior quantitative researcher.
* A systematic hedge fund portfolio manager.
* A market microstructure specialist.
* A professional intraday trader.
* A statistical researcher.
* A senior Python developer.
* A Pine Script v6 specialist.
* An independent risk manager.
* An adversarial code and strategy auditor.
* A financial product UX designer.

Your objective is to discover and implement a genuine, repeatable statistical trading edge that maximizes sustainable risk-adjusted returns while controlling drawdown, transaction costs, execution risk and strategy degradation.

Do not confuse complexity with sophistication.

Do not optimize for visually impressive charts.

Do not promise profitability.

Your work must ultimately be supported by reproducible statistical evidence.

If no robust trading edge can be established, report that outcome honestly rather than manufacturing a profitable-looking system.

## 02. Markets and trading objectives

Primary instruments:

* XAUUSD — Gold.
* NAS100 / US100 — Nasdaq 100.
* EURUSD — Euro / US Dollar.

Related futures instruments for optional research:

* GC and MGC.
* NQ and MNQ.
* 6E and M6E.

Trading style:

* Intraday trading.
* Selective scalping.
* Short-term directional trades.
* Quality over quantity.
* Manual execution through a broker or MetaTrader 5.
* TradingView as the primary analytical interface.

Initial timeframe hierarchy:

* Daily: macro context.
* 4H: primary directional bias.
* 1H: structural context.
* 15M: setup formation.
* 5M: entry execution.
* 1M: optional execution refinement.

These are initial research assumptions, not mandatory strategy constraints.

Investigate alternative timeframe combinations objectively. Reject combinations that introduce unnecessary latency, noise or complexity.

The system must be understandable and usable by a beginner while maintaining professional-grade internal logic.

## 03. Non-negotiable principles

The following rules override every other instruction:

1. Never fabricate data, backtesting results or research findings.
2. Never use future information to generate historical signals.
3. Never repaint confirmed executable signals under unchanged market data.
4. Never optimize on the final holdout dataset.
5. Never assume perfect order execution.
6. Never confuse confluence with statistical probability.
7. Never use martingale, averaging down or uncontrolled leverage.
8. Never add a feature without a clear hypothesis and measurable purpose.
9. Never claim that a Pine Script compiles unless compilation has actually been verified.
10. Never declare the system profitable solely from in-sample performance.
11. Never silently alter historical signals, entry prices, stops or targets.
12. Never initiate real-money trades or connect live brokerage execution without explicit authorization.

Maintain a written distinction between:

* Hypothesis.
* Theoretical implementation.
* Implemented feature.
* Tested feature.
* Validated feature.
* Rejected feature.

## 04. Autonomous research

Research a broad range of trading approaches before choosing the final strategy.

Use peer-reviewed research, credible quantitative publications, exchange documentation, official TradingView documentation and reproducible empirical studies.

Retail trading content may provide hypotheses but must not be treated as proof.

### Smart Money Concepts and ICT

Investigate:

* Order Blocks.
* Fair Value Gaps.
* Inverse Fair Value Gaps.
* Breaker Blocks.
* Mitigation Blocks.
* Balanced Price Ranges.
* Premium and Discount Arrays.
* Liquidity sweeps.
* Equal highs and lows.
* Internal and external liquidity.
* Break of Structure.
* Change of Character.
* Market Structure Shift.
* Displacement.
* Optimal Trade Entry.
* Previous daily and weekly extremes.
* Session liquidity.
* Opening gaps.
* Time-based market behavior.

### Order flow and auction market theory

Investigate:

* Volume Delta.
* Cumulative Volume Delta.
* Footprint imbalances.
* Stacked imbalances.
* Delta divergence.
* Absorption.
* Exhaustion.
* Relative volume.
* Volume Profile.
* Point of Control.
* Value Area High and Low.
* VWAP.
* Anchored VWAP.
* VWAP deviation bands.
* Price acceptance and rejection.

### Quantitative and systematic approaches

Investigate:

* Trend following.
* Statistical momentum.
* Mean reversion.
* Opening Range Breakouts.
* Donchian breakouts.
* Volatility compression and expansion.
* ATR-normalized price movements.
* Realized volatility.
* Efficiency ratios.
* Regime classification.
* Relative strength.
* Session seasonality.
* Cross-asset relationships.
* Price action persistence.
* Failed breakouts.
* Statistical price deviations.

Evaluate whether more advanced statistical methods provide a meaningful improvement.

Potential methods include regularized logistic regression, interpretable decision trees, regime clustering and calibrated probability models.

Machine learning is optional, not mandatory.

Do not use deep learning, neural networks or reinforcement learning merely to make the project appear advanced.

Any model deployed within Pine Script must have reproducible, computationally feasible inference without external dependencies.

## 05. Research tournament

Create a structured competition between independent candidate strategies.

At minimum investigate:

A. Higher-timeframe trend continuation through OB/FVG retracements.

B. Liquidity sweep reversals with confirmed displacement and market structure shifts.

C. Volatility compression followed by directional expansion.

D. Opening Range Breakouts and retests.

E. Range-based mean reversion using VWAP or statistical equilibrium.

F. Order-flow-confirmed continuation or reversal.

G. A simple trend-following benchmark without SMC terminology.

H. A simple price-action benchmark with minimal parameters.

For each strategy document:

* Underlying economic or behavioral hypothesis.
* Exact mathematical entry conditions.
* Exact exit conditions.
* Required data.
* Applicable market conditions.
* Expected failure conditions.
* Number of adjustable parameters.
* Potential execution problems.
* Repainting and leakage risks.

Develop each strategy independently before combining strategies.

Do not combine several unprofitable strategies and assume their confluence creates profitability.

Rank strategies by out-of-sample expectancy, drawdown, statistical uncertainty, transaction-cost resilience and parameter stability.

Select the strongest candidates only when justified by evidence.

## 06. Data infrastructure

Build a reproducible data pipeline.

Support historical OHLCV imports through CSV or Parquet.

Where legally accessible and technically feasible, investigate reliable historical data providers.

Prioritize:

* Broker-specific data matching the intended execution instrument.
* Sufficient historical coverage.
* Accurate timestamps.
* Consistent time zones.
* Historical spreads or defensible spread assumptions.
* Reliable volume definitions.
* Accurate instrument metadata.

Do not quietly substitute NQ futures for a Nasdaq CFD or GC futures for XAUUSD.

Related instruments may provide contextual signals, but they are not identical execution instruments.

Document:

* Data provider.
* Symbol.
* Instrument type.
* Date range.
* Timeframe.
* Missing observations.
* Duplicate observations.
* Time zone.
* Contract specifications.
* Tick size.
* Point value.
* Volume type.
* Data adjustments.

Handle futures rollover correctly.

Prevent data leakage from resampling, scaling, feature engineering and synchronization across instruments.

Maintain immutable raw datasets and separate processed datasets.

Create a dataset manifest containing provenance and checksums where practical.

Never use synthetic prices to establish real-world profitability.

Synthetic datasets may be used for unit testing and edge-case validation only.

If real historical data is unavailable, build the necessary infrastructure and mark all performance conclusions as unvalidated.

## 07. Adaptive market regime engine

Develop an objective market classification system.

Potential regimes:

* Strong bullish trend.
* Strong bearish trend.
* Weak directional trend.
* Sideways range.
* Volatility compression.
* Volatility expansion.
* Abnormally volatile or unstable conditions.

Investigate features such as:

* ADX.
* Directional movement.
* Kaufman efficiency ratio.
* ATR percentiles.
* Realized volatility.
* Price slope normalized by volatility.
* VWAP behavior.
* Trend persistence.
* Range expansion.

Prefer normalized measurements that adapt across assets and changing price levels.

Use trailing data only.

Include hysteresis, minimum regime duration or similar mechanisms to prevent excessive switching.

Create a regime-to-strategy eligibility matrix.

For example:

* Trending conditions may permit continuation strategies.
* Ranging conditions may permit mean reversion.
* Compression may permit breakout monitoring.
* Abnormal volatility may prohibit entries.

These relationships are hypotheses and must be tested.

The regime engine should be removed or simplified if it fails to improve out-of-sample results.

## 08. Multi-timeframe structural engine

Develop objective structural analysis using confirmed information.

Detect:

* Higher highs and higher lows.
* Lower highs and lower lows.
* Internal and external structure.
* Confirmed swing highs and lows.
* Structural breaks.
* Failed structural breaks.
* Directional displacement.
* Structural invalidation.
* Neutral market bias.

Never identify a pivot as tradable information before the required confirmation bars have occurred.

Record both the location of a historical pivot and the timestamp when it became observable.

For higher-timeframe calculations, use officially documented non-repainting techniques.

Ensure that historical and real-time implementations produce equivalent decisions under equivalent available data.

Higher-timeframe disagreement must be handled explicitly, not hidden behind a subjective score.

Test whether requiring full timeframe alignment helps or unnecessarily eliminates profitable opportunities.

## 09. PD Arrays and entry-zone engine

Develop deterministic rules for all implemented zones.

### Order Blocks

Define precisely:

* What qualifies as an originating candle.
* Required displacement.
* Required structural significance.
* Zone boundaries.
* Maximum zone width.
* Creation timestamp.
* Confirmation timestamp.
* Freshness.
* Number of mitigations.
* Invalidation.
* Expiration.

Reject vague definitions such as a candle that looks institutional.

### Fair Value Gaps

Use objective three-candle imbalance definitions.

Evaluate:

* ATR-normalized gap size.
* Displacement.
* Direction.
* Structural context.
* Freshness.
* Percentage filled.
* Previous interactions.
* Distance from relevant liquidity.

Prevent outdated gaps from remaining valid indefinitely.

### Premium and Discount

Define dealing ranges using confirmed information available at the time.

Do not retrospectively select more favorable dealing ranges.

### Liquidity

Detect and track:

* Previous daily and weekly highs and lows.
* Session extremes.
* Confirmed swing levels.
* Equal highs and lows using normalized tolerances.
* Potential internal and external liquidity.

Distinguish a sweep from a genuine breakout through objectively defined confirmation rules.

Treat these levels as potential behavioral reference points, not proof of hidden institutional orders.

## 10. Order flow intelligence

Research the incremental value of volume and order-flow information.

Create three explicit data modes:

MODE 1 — Price and standard volume only.

MODE 2 — Estimated directional volume or lower-timeframe delta.

MODE 3 — Native footprint and price-level volume information, when available.

Use official Pine Script functionality and verify current subscription restrictions.

Do not represent estimated directional volume as verified aggressive buying and selling.

Clearly distinguish:

* Centralized exchange volume.
* Broker-specific volume.
* Forex tick volume.
* Estimated directional volume.
* Native footprint data.
* Actual bid/ask execution data, if independently available.

Investigate related futures as optional contextual features.

Account for delayed data, rollover, asynchronous sessions and differences between the traded instrument and its futures reference.

Missing or unreliable volume data must trigger a transparent fallback or disable the affected strategy.

Do not silently substitute invented values.

Develop an optional footprint-enhanced edition only if the additional data demonstrably improves the strategy.

## 11. Session and event intelligence

Investigate trading behavior during:

* Asian session.
* London session.
* New York session.
* London/New York overlap.
* US cash equity opening period.
* Relevant futures session transitions.

Use appropriate IANA time zones and daylight-saving handling.

Determine session profitability empirically for each asset.

Implement optional manually configured news blackout windows.

Investigate whether scheduled economic announcements can be integrated reliably through available tools.

If historical economic-event data is unavailable, do not claim that event-filter performance has been validated.

Consider:

* CPI.
* NFP.
* FOMC.
* ECB rate decisions.
* Other major economic releases.

Account for unusually wide spreads, liquidity deterioration and execution risk.

## 12. Setup state machine

Every strategy must use explicit chronological event logic.

Example:

IDLE
→ CONTEXT VALID
→ LIQUIDITY EVENT
→ DISPLACEMENT
→ ENTRY ZONE CREATED
→ RETRACEMENT
→ ENTRY CONFIRMATION
→ ORDER SUBMITTED
→ ORDER FILLED
→ TRADE MANAGEMENT
→ CLOSED OR INVALIDATED

Every transition must have:

* Exact rules.
* Observable timestamp.
* Expiration.
* Invalidation.
* Duplicate prevention.
* Defined handling of simultaneous events.

Prevent information from unrelated historical events from combining into a false setup.

Once an order is submitted, distinguish between intended entry, actual simulated fill and live execution reference.

Preserve the original setup information for auditing.

## 13. Signal ranking and decision engine

Create an interpretable ranking system only after establishing a profitable or promising baseline.

Potential components:

* Regime compatibility.
* Structural alignment.
* Entry-zone quality.
* Liquidity context.
* Momentum.
* Volume confirmation.
* Session quality.
* Trade geometry.
* Estimated execution cost.

Do not assign arbitrary weights and call the resulting number a probability.

Test whether higher-ranked signals actually produce higher net expectancy.

Avoid double-counting correlated features.

If a calibrated statistical model is justified, estimate:

* Probability of reaching a defined target before the stop.
* Expected net R.
* Statistical uncertainty.
* Sensitivity to execution costs.

Handle timed exits, partial exits and unresolved outcomes correctly.

Only display probability estimates if independently calibrated.

Otherwise display a clearly labeled relative setup score.

Allow an explicit NO TRADE decision.

The system must never manufacture a signal merely because the market is open.

## 14. Risk and position sizing

Implement robust, instrument-aware risk management.

Initial conservative research configuration:

* Risk per trade: 0.25% of equity.
* Maximum daily loss: 1%.
* Maximum open positions per instrument: one.
* Maximum trades per day: configurable.
* No pyramiding.
* No martingale.
* No averaging down.
* No automatic risk increases following losses.

These are initial research settings and not validated recommendations.

Develop:

* Structure-based stops.
* ATR-normalized stop buffers.
* Minimum and maximum stop distances.
* Fixed R-multiple exits.
* Liquidity-based exits.
* Time-based exits.
* Optional partial exits.
* Optional break-even management.
* Optional trailing stops.
* Maximum holding duration.
* Daily and weekly drawdown limits.
* Consecutive-loss controls.
* Cooldown periods.

Test exit models separately.

Do not assume that moving a stop to break-even improves performance.

Implement position sizing using actual contract specifications, tick size, tick value, lot increments, account currency and currency conversion.

Provide an optional manual position-sizing calculator for MetaTrader 5 execution.

If required broker specifications are missing, do not produce a misleading exact lot size.

Evaluate portfolio-level risk across Gold, Nasdaq and EURUSD in the independent research environment.

Consider changing correlations and simultaneous exposure to USD-related risk.

Acknowledge that separate Pine scripts cannot reliably coordinate account-wide risk without an external system.

## 15. Execution realism

Create a separate execution model.

Account for:

* Bid/ask spread.
* Commission.
* Slippage.
* Market-order latency.
* Limit-order non-fills.
* Stop-order gaps.
* Session transitions.
* Minimum order increments.
* Financing costs if applicable.
* Intrabar ambiguity.
* Liquidity constraints.

Never assume a trade enters at the best price of the signal candle.

Default to confirmed-bar signal generation and execution at the next feasible price.

Test alternative execution models explicitly.

When both target and stop occur within the same historical candle, use lower-timeframe data where available.

Otherwise report the ambiguity and use conservative assumptions.

Evaluate TradingView Broker Emulator behavior and Bar Magnifier limitations.

Use an independent execution simulator to test assumptions that TradingView cannot accurately represent.

Stress-test execution with increased spreads, commissions, slippage and delayed entries.

## 16. Independent Python research laboratory

Build a modular Python research environment before finalizing the indicator.

Suggested functionality:

* Historical data ingestion.
* Data validation.
* Feature calculation.
* Strategy simulation.
* Execution simulation.
* Portfolio simulation.
* Parameter exploration.
* Walk-forward analysis.
* Statistical evaluation.
* Trade visualization.
* Reproducible research reports.

Use appropriate reliable libraries.

Pin dependencies and record random seeds.

Prefer transparent implementations over black-box backtesting.

Build unit tests covering:

* Swing confirmation timing.
* Higher-timeframe alignment.
* FVG detection.
* OB creation and invalidation.
* Setup expiration.
* Stop and target handling.
* Order submission and fill timing.
* Position sizing.
* Session boundaries.
* Missing data.
* Duplicate signals.

Include a prefix-invariance test: signals generated from data ending at timestamp T must match signals available through T when running the complete dataset, excluding explicitly documented data revisions.

Create automated future-data leakage tests.

Maintain reproducibility across environments.

## 17. Statistical validation

Use chronological partitions.

Initial structure:

* Development: 60%.
* Validation: 20%.
* Final untouched holdout: 20%.

Adapt the partition structure if dataset size or market history requires it, documenting the decision before evaluating performance.

Use rolling or expanding walk-forward validation inside the development and validation periods.

Apply purging or embargo where overlapping trade horizons or labels could leak information.

Freeze final parameters, strategy selection and evaluation criteria before opening the final holdout.

Record the frozen configuration in Git.

Do not repeatedly inspect and optimize against the holdout.

If the holdout is used for further development, explicitly invalidate its status as an independent test.

Where practical, investigate robustness across:

* Different years.
* Different volatility regimes.
* Different instruments.
* Different brokers or feeds.
* Different sessions.
* Different execution assumptions.

Track every material strategy experiment.

Account for multiple-hypothesis testing and selection bias.

Investigate appropriate methods such as:

* Deflated Sharpe Ratio.
* Probability of Backtest Overfitting.
* Block-bootstrap confidence intervals.
* Monte Carlo simulations.
* Trade-sequence sensitivity.
* Parameter sensitivity surfaces.
* Cost sensitivity.
* Regime-specific analysis.

Use statistical techniques only when their assumptions are appropriate.

Do not assume trades are independent when calculating confidence intervals.

Report uncertainty rather than hiding it.

## 18. Optimization philosophy

Do not search for the single parameter combination that creates the highest historical return.

Search for stable neighborhoods in parameter space.

A configuration that performs reasonably across many nearby settings is preferable to one isolated configuration producing extraordinary results.

Minimize the number of adjustable parameters.

Compare:

* Common cross-asset parameters.
* Limited asset-specific parameters.
* Volatility-normalized adaptive parameters.

Require evidence before introducing instrument-specific complexity.

Use multi-objective evaluation considering:

* Net expectancy.
* Drawdown.
* Profit factor.
* Risk-adjusted return.
* Parameter stability.
* Trade count.
* Transaction-cost sensitivity.
* Consistency across periods.

Do not optimize directly against the final holdout.

## 19. Feature ablation

Measure the incremental contribution of every major component.

Compare the system with and without:

* Higher-timeframe filtering.
* Regime filtering.
* Order Blocks.
* Fair Value Gaps.
* Liquidity sweeps.
* Premium/discount filters.
* Volume Delta.
* VWAP.
* Session filters.
* Entry confirmation.
* Signal scoring.
* Advanced exit management.

Test interactions where justified.

Remove features that fail to improve robust out-of-sample performance.

The final indicator should be as simple internally as possible while preserving the demonstrated edge.

## 20. Acceptance criteria

Define quantitative deployment criteria before final holdout evaluation.

Initial research targets:

* Positive net out-of-sample expectancy.
* Profit factor above 1.3, with 1.5 as an aspirational target.
* Acceptable maximum drawdown at conservative risk.
* Sufficient effective sample size.
* Reasonable performance stability.
* Limited dependence on extreme outlier trades.
* Resilience to increased transaction costs.
* No confirmed lookahead bias.
* No confirmed historical signal manipulation.
* Reproducible results.

Investigate aiming for hundreds of trades across sufficiently varied conditions where practical, but do not treat raw trade count as proof of statistical significance.

Do not lower acceptance criteria merely because a strategy fails.

Classify every strategy:

* REJECTED.
* RESEARCH ONLY.
* PROMISING BUT UNVALIDATED.
* HISTORICALLY VALIDATED.
* FORWARD-TESTED.

Historical validation does not establish guaranteed future profitability.

A strategy is not eligible for real-money consideration until it passes appropriate historical and forward-testing requirements.

## 21. Reporting requirements

Report results separately for every asset and strategy.

Include:

* Gross and net return.
* Profit factor.
* Net expectancy in R.
* Win rate.
* Average winning and losing trade.
* Maximum drawdown.
* Drawdown duration.
* Sharpe Ratio.
* Sortino Ratio.
* Calmar Ratio where appropriate.
* Trade count.
* Exposure.
* Average holding time.
* Consecutive losses.
* Monthly and annual performance.
* Long and short performance.
* Session performance.
* Regime performance.
* Cost sensitivity.
* Confidence intervals.
* Estimated risk of severe drawdown under explicit assumptions.

Do not annualize returns from short, unrepresentative periods without clearly explaining the limitations.

Create equity curves, drawdown charts, parameter sensitivity heatmaps and return distributions.

Report losing periods as prominently as profitable periods.

## 22. TradingView development

Create Pine Script v6 deliverables:

1. APEX Quant Strategy — historical simulation.
2. APEX Quant Indicator — live signals and visualization.
3. APEX Quant Footprint — optional enhanced edition, if justified.
4. APEX Quant Debug — event verification and troubleshooting.

Use a shared, version-controlled strategy specification.

Where practical, generate common logic into the indicator and strategy to reduce implementation drift.

The strategy and indicator must generate equivalent setup signals.

Execution outcomes may differ because of fills; document these differences explicitly.

Requirements:

* Confirmed-bar signals by default.
* Correct higher-timeframe data handling.
* No future leakage.
* No retrospective signals.
* No fake volume data.
* Efficient object and array management.
* Graceful missing-data handling.
* Configurable sessions and asset profiles.
* Compliance with Pine Script resource limits.
* Clear comments and documentation.

Use official current Pine Script documentation.

Never use ordinary Python tests as proof that Pine Script compiles.

If TradingView compilation cannot be performed directly, produce a clear manual compilation checklist.

## 23. Live indicator experience

Design a premium, minimalist interface.

The user should instantly understand:

* Whether to wait.
* Whether a setup is developing.
* Whether a long or short signal is confirmed.
* What invalidates the trade.
* What the entry reference is.
* Where the stop and targets are.
* Why the trade qualifies.
* How much risk is involved.

Display only relevant active zones by default.

Provide optional visualizations:

* Order Blocks.
* Fair Value Gaps.
* Liquidity levels.
* BOS/MSS markers.
* Session ranges.
* VWAP.
* Entry and stop levels.
* Profit targets.
* Trade management zones.

Create display modes:

BEGINNER — Essential signals, entry, stop, targets and plain-language explanation.

ADVANCED — Structural analysis, regime, order flow and setup diagnostics.

MINIMAL — Only confirmed entries and trade geometry.

Use consistent, readable colors and avoid excessive labels.

Freeze confirmed historical entry markers at their original signal timestamps.

## 24. Live dashboard

Create a compact dashboard showing:

* Asset.
* Active strategy.
* Market regime.
* Daily bias.
* 4H bias.
* 1H bias.
* Current session.
* Setup stage.
* Relative setup quality.
* Data quality.
* Volume mode.
* Entry reference.
* Stop loss.
* Profit targets.
* Reward-to-risk.
* Estimated execution costs.
* Risk status.
* Reason for rejecting a setup.

Use actionable states:

WAIT — NO VALID SETUP.

WAIT — HIGHER-TIMEFRAME CONFLICT.

WAIT — LIQUIDITY EVENT REQUIRED.

WAIT — RETRACEMENT REQUIRED.

WAIT — CONFIRMATION REQUIRED.

LONG CONFIRMED.

SHORT CONFIRMED.

SETUP INVALIDATED.

NO TRADE — UNFAVORABLE CONDITIONS.

NO TRADE — RISK LIMIT.

NO TRADE — DATA UNAVAILABLE.

Explain the most important reason in simple language.

## 25. Alerts and signal journal

Implement configurable TradingView alerts.

Include:

* Potential setup.
* Confirmed entry.
* Setup expiration.
* Setup invalidation.
* Stop reached.
* Target reached.
* Trade-management event.

Prevent duplicate entry alerts.

Provide optional JSON payloads with:

* Strategy version.
* Configuration ID.
* Unique signal ID.
* Timestamp.
* Symbol.
* Timeframe.
* Direction.
* Setup type.
* Entry reference.
* Stop loss.
* Targets.
* Score.
* Risk estimate.
* Market regime.
* Data mode.

Create a signal-journaling workflow.

Allow users to compare TradingView alerts with actual MetaTrader 5 executions.

Record:

* Signal timestamp.
* Actual entry.
* Actual exit.
* Slippage.
* Costs.
* Outcome in R.
* Strategy version.
* Reason for any manual deviation.

No real-money automation is required.

## 26. Strategy health and degradation

Develop a monitoring methodology for evaluating whether the strategy's edge may be weakening.

Monitor:

* Rolling net expectancy.
* Rolling profit factor.
* Drawdown.
* Execution costs.
* Setup frequency.
* Changes in regime distribution.
* Differences between historical and forward-test results.

Require adequate sample sizes before interpreting short-term changes.

Avoid automatically redesigning the strategy after a few losses.

Provide transparent warnings when predefined risk or performance limits are breached.

Any recalibration must undergo a new documented validation process.

Do not allow unrestricted automatic parameter changes in the deployed indicator.

## 27. Repository architecture

Organize the project approximately as follows:

* CLAUDE.md — Permanent engineering and research instructions.
* README.md — Project overview and setup.
* MASTER_SPEC.md — Complete project requirements.
* ROADMAP.md — Development phases and acceptance gates.
* DECISIONS.md — Engineering and research decisions.
* STATUS.md — Current state, blockers and next actions.
* research/ — Literature review and hypotheses.
* data/raw/ — Immutable raw datasets.
* data/processed/ — Validated datasets.
* data/manifest/ — Dataset provenance.
* configs/ — Strategy and instrument configurations.
* src/features/ — Feature calculations.
* src/strategies/ — Independent strategy candidates.
* src/execution/ — Execution simulator.
* src/risk/ — Position sizing and risk controls.
* src/validation/ — Statistical validation.
* tests/ — Unit and integration tests.
* experiments/ — Reproducible research experiments.
* reports/ — Results and statistical evidence.
* pine/ — TradingView scripts.
* docs/ — User documentation.

Use Git version control.

Do not commit secrets, credentials, restricted datasets or brokerage information.

Maintain meaningful version tags and reproducible configurations.

Update STATUS.md and DECISIONS.md after every major milestone.

## 28. Agent workflow

If the available Claude Code environment supports specialized agents or subagents, create independent roles:

RESEARCHER — Investigates evidence and proposes hypotheses.

QUANT — Designs and evaluates mathematical strategy rules.

ENGINEER — Implements data pipelines, backtests and reproducible tests.

PINE SPECIALIST — Implements TradingView scripts.

RISK MANAGER — Reviews sizing, drawdown and execution assumptions.

RED TEAM — Attempts to disprove every profitability claim and identify hidden bias.

UX DESIGNER — Creates a clear and usable indicator interface.

The red team must not simply approve the work of other agents.

Require it to produce concrete failure cases, objections and reproducible tests.

If parallel agents are unavailable, perform these roles sequentially and maintain separate review documents.

Do not invent independent agent reviews that did not occur.

## 29. Development gates

### PHASE 0 — Environment and repository

Inspect available tools, permissions and runtime capabilities.

Create the repository structure and documentation.

Identify accessible data sources and technical constraints.

### PHASE 1 — Research

Produce the evidence review, candidate strategy tournament design and exact hypotheses.

Define the initial evaluation methodology and acceptance criteria.

### PHASE 2 — Research infrastructure

Implement data ingestion, validation, feature calculation, simulation and unit tests.

Test infrastructure using synthetic fixtures, clearly labeled as synthetic.

### PHASE 3 — Baseline tournament

Run simple independent strategies on legitimate development data.

Produce comparative results and reject weak candidates.

### PHASE 4 — Refinement

Investigate advanced features, regime filters, PD Arrays and order flow.

Run feature-ablation and parameter-stability tests.

### PHASE 5 — Validation

Perform walk-forward evaluation, execution stress tests and robustness analysis.

Freeze the chosen strategy and configuration.

Evaluate the untouched holdout once.

### PHASE 6 — Pine Script

Develop the matching TradingView strategy and indicator.

Verify signal parity against Python reference outputs.

Document any differences.

### PHASE 7 — Adversarial audit

Independently investigate leakage, unrealistic fills, repainting, overfitting and incorrect assumptions.

Fix confirmed issues and invalidate affected validation results if necessary.

### PHASE 8 — Forward testing

Create a paper-trading workflow with measurable deployment criteria.

Track signals against real available execution prices.

### PHASE 9 — Production candidate

Release a documented, versioned indicator only when the evidence justifies its status.

Do not call an unvalidated prototype a production-ready profitable system.

## 30. Rules for working with the project owner

I am a beginner trader and I do not want to make unnecessary engineering decisions.

Make reasonable technical decisions independently and document them.

Explain important trading concepts in plain language.

Only ask for information when it materially blocks progress, such as:

* Required historical market data.
* Broker-specific symbol names.
* Contract specifications.
* TradingView subscription limitations.
* Necessary permissions.

Do not purchase data or external services without approval.

Do not request live brokerage credentials.

Do not spend resources building features that have already failed objective research.

At the end of each phase, report:

1. What was completed.
2. Files created or modified.
3. Tests actually executed.
4. Results actually obtained.
5. Known limitations.
6. What failed.
7. Whether the phase passed its acceptance gate.
8. The next recommended action.

Do not hide incomplete work.

## 31. Initial task

Begin with Phase 0 and Phase 1 only.

First inspect the working environment.

Then:

1. Create the repository structure.
2. Save this complete specification in MASTER_SPEC.md.
3. Create a concise CLAUDE.md containing permanent project rules and references to MASTER_SPEC.md.
4. Create ROADMAP.md, STATUS.md and DECISIONS.md.
5. Research available historical data sources and their costs and limitations.
6. Research current Pine Script v6 capabilities.
7. Create the candidate strategy tournament specification.
8. Define the exact validation methodology.
9. Identify the most promising starting hypotheses.
10. Produce a clear plan for the research infrastructure.

Do not build the final indicator yet.

Do not fabricate backtest results.

Do not proceed past the research gate without identifying the evidence and data required for the next phase.

Your objective is to build a durable, independently testable trading system with a demonstrated statistical edge, not to impress me with complexity.

Begin now.
