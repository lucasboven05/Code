# 00 — Environment audit (Phase 0)

> **AMENDMENT 2026-11-27 (owner instruction, DECISIONS D-015/D-016):** HistData and Dukascopy are **not used** (licensing uncertain; Dukascopy's terms restrict automated extraction; no scraping). The primary data source is the owner's own **MT5 broker data** exported locally with `tools/mt5_export`, and it **stays on the owner's PC**. Text below that recommends HistData/Dukascopy is kept as history and is superseded by this note.

Date: 2026-11-27. Everything below was observed in this session unless marked `UNVERIFIED`.

## Runtime
| Item | Observed |
|---|---|
| OS / CPU / RAM / disk | Linux 6.18, 4 cores, 16 GB RAM, ~61 GB free |
| Python | 3.13.18 |
| Installed libs | numpy 2.5.3, pandas 3.0.5, pytest 9.1.1, PyYAML 6.0.3 |
| Not installed (pip dry-run succeeded, i.e. installable via PyPI proxy) | pyarrow, scipy, statsmodels, scikit-learn, matplotlib |
| Node | v22.23.5 |
| Chromium + Playwright | pre-installed per environment notes (not exercised; could be used for chart screenshots later) |
| Git | repo on branch `claude/apex-quant-system-nhxjvs`; only commit is the initial README. No PR created (not requested). |
| Subagents | The `Agent` tool exists, but this session's rules forbid spawning agents unless explicitly asked. **Decision: roles are performed sequentially by one model; reviews are labelled as such** (DECISIONS D-003). |

## Network (egress goes through a policy proxy)
| Host | Result | Meaning |
|---|---|---|
| pypi.org | 200 | Python packages installable |
| tradingview.com Pine docs | 200 | Official Pine v6 docs readable (used in 02) |
| www.histdata.com | 200; **one file was fetched once as a feasibility probe** | **Retracted/superseded:** the owner has since said not to scrape providers. That single request went through the site's download form; the file was deleted from the sandbox and never committed. No further HistData access will be made. |
| datafeed.dukascopy.com | **connection reset by proxy** | Not reachable from this sandbox (blocked host). Not routed around. |
| stooq.com | no connection | unavailable |
| query1.finance.yahoo.com | 200 on one probe / 429 on another | unreliable; and unsuitable for validation (see 01) |
| data.binance.vision, fred.stlouisfed.org, api.github.com | 200 | reachable, not primary candidates |
| databento.com, polygon.io | 301 (site reachable) | APIs need keys; paid — not touched |

## What this environment CANNOT do
- **Cannot compile or run Pine Script.** There is no TradingView/Pine compiler here. Per rule 9, no Pine file will be called "compiling" until the owner (or a verified tool) compiles it in TradingView; a manual checklist will accompany every Pine deliverable.
- Cannot read the owner's broker (MT5) history, TradingView plan, or chart data.
- Cannot reach Dukascopy's feed (blocked), so any Dukascopy data must come from the owner's machine or an allowlist change the owner approves.
- Has no verified access to economic-calendar history (see 01 §Events).

## Phase 0 gate
Passed: environment inspected, constraints identified, repo skeleton created, data/tooling feasibility probed with real requests.
