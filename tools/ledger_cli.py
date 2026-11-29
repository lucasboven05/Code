"""Free external journal workflow (no accounts, no credentials, no paid service): paste the APEX alert texts you received (or the journal lines in them) into a text file and run

    python tools/ledger_cli.py alerts.txt [--cost-r 0.1] [--actual my_trades.csv]

It reads the `APEXJ|2|...` lines (version 1 still accepted), prints the forward-journal report (preparation -> setup conversion, false warnings, lead time from the OBSERVED time, missed / cancelled
rates, net expectancy and drawdown in R from TARGET / STOP events) and, if you pass your own trade records (--actual), the ACTUAL execution statistics SEPARATELY. Nothing is uploaded; nothing is inferred
about trades you did not record. The text of alerts you saved is the only thing that survives a TradingView script reload."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from live import journal, performance  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("alerts", nargs="?", help="text file containing the alert messages / journal lines")
    ap.add_argument("--pine-ledger", help="text file holding the APEX_LEDGER_HISTORICAL line from the TradingView Pine Logs: recomputes the Pine panel numbers independently")
    ap.add_argument("--cost-r", type=float, default=0.0, help="assumed cost per trade in R (default 0)")
    ap.add_argument("--actual", help="CSV of trades YOU executed: uid,symbol,cand,dir,entry_t,exit_t,entry,exit,lots,net[,risk0]")
    a = ap.parse_args(argv)
    if a.pine_ledger:
        recs, head = performance.parse_pine_ledger(Path(a.pine_ledger).read_text(encoding="utf-8", errors="replace"))
        m = performance.metrics_from_pine_records(recs, float(head.get("init", 10000.0)))
        print("Independent recomputation of the Pine HISTORICAL SIMULATION ledger (header:", head, ")")
        for k, v in m.items():
            print(f"  {k}: {v}")
        print("This verifies the arithmetic of the Pine ledger only; it is a simulation, not evidence of an edge.")
        if not a.alerts:
            return 0
    if not a.alerts:
        ap.error("give an alerts file or --pine-ledger")
    events = journal.parse(Path(a.alerts).read_text(encoding="utf-8", errors="replace"))
    print(journal.report(events, a.cost_r))
    print("\nObserved events are copies of what the script actually requested; delivery by TradingView is not verifiable.")
    if a.actual:
        led = performance.Ledger()
        n = performance.import_actual_csv(Path(a.actual).read_text(encoding="utf-8"), led)
        m = led.metrics("ACTUAL")
        print(f"\nACTUAL executions (recorded by you; {n} imported; never mixed with the simulated categories)")
        print(f"closed {m['closed']}  wins {m['wins']}  losses {m['losses']}  breakeven {m['breakeven']}  win rate {m['win_rate']}  net {m['net_profit']:.2f}  profit factor {m['profit_factor']}  max drawdown {m['max_drawdown']:.2f}")
        print(m["sample"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
