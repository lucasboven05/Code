"""Build the two TradingView scripts from ONE shared engine (so the indicator and the Strategy-Tester script cannot drift apart).
    python pine/build.py            -> pine/APEX_Research_Indicator.pine, pine/APEX_Research_Strategy.pine
NOT COMPILED IN TRADINGVIEW by the build (rule 9): `tools/check_pine.py` only parses and lints."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
OPTS = ['"H Inside-bar breakout"', '"D1 ORB breakout"', '"D2 ORB retest"', '"E2 Z-score mean reversion"', '"C Compression breakout"', '"B Sweep + MSS"',
        '"A FVG / OB zone retracement"']
NOTICE = """// =====================================================================================================================================
// EXPERIMENTAL RESEARCH PROTOTYPE - UNVALIDATED. Not financial advice. No edge has been demonstrated: the six setups below are pre-registered
// research candidates whose Python validation has not run on market data yet. Defaults are ONE pre-registered grid cell each, not tuned values.
// APEX Intelligence layer (state machine, arbitration, live early warnings, alerts) is an experimental analysis display: it validates nothing, claims no
// probability and executes nothing. Where several candidates are active it abstains (NO TRADE).
// Compile status in TradingView: UNVERIFIED (generated and parse-checked offline only). Chart data (FXCM/IG) differs from the FundingPips MT5 feed:
// signals will NOT match MT5 exactly. Manual execution only; no automation, no copying, no account connection.
// Source of truth: repository pine/src/*.pine, built with pine/build.py.
// ====================================================================================================================================="""


UI_MODE = """G_MODE = "0 Display mode"
uiMode = input.string("SIMPLE", "Display mode", options=["SIMPLE", "STANDARD", "RESEARCH"], group=G_MODE, tooltip="SIMPLE: a clean panel + only the current setup on the chart. STANDARD: adds the setup's strategy name, net R:R, trend, costs, zones and reference-level names. RESEARCH: adds the single-candidate filter, every candidate's state, classic per-signal labels with history and the full risk table. SIMPLE and STANDARD always run every candidate.")
isSimple = uiMode == "SIMPLE"
isStandard = uiMode == "STANDARD"
isResearch = uiMode == "RESEARCH"
"""


def build(kind: str) -> str:
    engine = (SRC / "engine.pine").read_text(encoding="utf-8")
    risk = (SRC / "risk_common.pine").read_text(encoding="utf-8")
    ui_inputs, sel_expr, force_ok = "", "setupSel", "true"
    if kind == "indicator":
        opts = "[" + ", ".join(OPTS + ['"ALL (indicator only)"']) + "]"
        default = "ALL (indicator only)"
        head = '//@version=6\nindicator("APEX Intelligence Indicator [EXPERIMENTAL]", shorttitle = "APEX-I", overlay = true, max_labels_count = 500, max_lines_count = 500, max_boxes_count = 500)\n'
        ui_inputs = UI_MODE
        sel_expr = 'isResearch ? setupSel : "ALL (indicator only)"'
        force_ok = "isResearch"
        tail = (SRC / "live_core.pine").read_text(encoding="utf-8") + (SRC / "indicator_ui.pine").read_text(encoding="utf-8")
    else:
        opts = "[" + ", ".join(OPTS) + "]"
        default = "H Inside-bar breakout"
        head = ('//@version=6\n// Commission (Properties tab): XAUUSD 0.025 per unit per side ($5/lot round turn); EURUSD 0.000025; Nasdaq 0. Slippage: set ticks in Properties.\n'
                'strategy("APEX Research Strategy [EXPERIMENTAL]", shorttitle = "APEX-S", overlay = true, initial_capital = 10000, default_qty_type = strategy.fixed, '
                'default_qty_value = 1, commission_type = strategy.commission.cash_per_contract, commission_value = 0.025, slippage = 0, pyramiding = 0, '
                'calc_on_every_tick = false, process_orders_on_close = false, fill_orders_on_standard_ohlc = true, margin_long = 5, margin_short = 5, '
                'max_labels_count = 500, max_lines_count = 500, max_boxes_count = 500)\n')
        tail = (SRC / "strategy_exec.pine").read_text(encoding="utf-8")
    engine = engine.replace("{{UI_INPUTS}}", ui_inputs).replace("{{SEL_EXPR}}", sel_expr).replace("{{FORCE_OK}}", force_ok).replace("{{SETUP_OPTIONS}}", opts).replace("{{DEFAULT_SETUP}}", default)
    first, rest = head.split("\n", 1)
    return first + "\n" + NOTICE + "\n" + rest + engine + risk + tail


def main():
    for kind, name in (("indicator", "APEX_Research_Indicator.pine"), ("strategy", "APEX_Research_Strategy.pine")):
        (HERE / name).write_text(build(kind), encoding="utf-8")
        print("built", name)


if __name__ == "__main__":
    main()
