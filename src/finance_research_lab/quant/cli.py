"""`finance-lab quant ...` subcommands. Imported lazily so the base CLI works without extras."""

from __future__ import annotations

import argparse


def _universe(args):
    from .universe import load_universe

    return load_universe(args.universe)


def _params(pairs: list[str] | None) -> dict:
    params = {}
    for pair in pairs or []:
        key, _, value = pair.partition("=")
        if not value:
            raise SystemExit(f"--param expects key=value, got {pair!r}")
        params[key] = int(value)
    return params


def data_update_cmd(args) -> int:
    from .data.store import update_universe

    universe = _universe(args)
    for r in update_universe(universe, args.symbols, data_dir=args.data_dir, full=args.full):
        mode = "full" if r.full_refresh else f"{r.added:+d}"
        print(f"{r.symbol:<10} {r.rows:>5} rows  {r.first} → {r.last}  ({mode})")
    return 0


def data_check_cmd(args) -> int:
    from .data.store import check_bars, read_raw_bars, reconcile

    universe = _universe(args)
    errors = 0
    for inst in universe.instruments:
        frame = read_raw_bars(inst.symbol, args.data_dir)
        repairs = []
        if inst.tracks and not frame.empty:
            frame, repairs = reconcile(frame, read_raw_bars(inst.tracks, args.data_dir))
        issues = check_bars(frame, inst.kind)
        errors += sum(i.level == "error" for i in issues)
        status = (
            "ok" if not issues else ("ERROR" if any(i.level == "error" for i in issues) else "warn")
        )
        print(f"{inst.symbol:<10} {status}")
        for r in repairs:
            print(f"    repaired  {r.describe()}")
        for issue in issues:
            print(f"    {issue.level:<9} {issue.message}")
    return 1 if errors else 0


def extra_update_cmd(args) -> int:
    from .data.extra import update_extra

    results = update_extra(
        _universe(args),
        args.datasets,
        symbols=args.symbols,
        data_dir=args.data_dir,
        pause=args.pause,
    )
    failed = 0
    for r in results:
        if r.error:
            failed += 1
            print(f"{r.dataset:<22} {r.key:<12} FAILED  {r.error}")
        else:
            print(f"{r.dataset:<22} {r.key:<12} {r.rows:>7} rows  last {r.last}  ({r.added:+d})")
    print(f"{len(results) - failed} ok, {failed} failed")
    return 1 if failed else 0


def extra_status_cmd(args) -> int:
    from .data.extra import list_extra

    rows = list_extra(args.data_dir)
    if not rows:
        print("nothing stored yet; run `finance-lab quant extra update`")
        return 0
    for dataset, key, n, first, last in rows:
        print(f"{dataset:<22} {key:<12} {n:>7} rows  {first} → {last}")
    return 0


def backtest_cmd(args) -> int:
    from .metrics import METRIC_LABELS, format_metric
    from .research import backtest_instrument

    universe = _universe(args)
    inst = universe.get(args.symbol)
    result = backtest_instrument(
        universe,
        inst,
        args.strategy,
        _params(args.param),
        start=args.start,
        end=args.end,
        data_dir=args.data_dir,
    )
    print(f"{inst.label} · {args.strategy} {result.params}")
    print(f"{'':<14}{'策略':>12}{'买入持有':>12}")
    s, b = result.metrics.as_dict(), result.benchmark_metrics.as_dict()
    for key, label in METRIC_LABELS.items():
        print(f"{label:<14}{format_metric(key, s[key]):>12}{format_metric(key, b[key]):>12}")
    print(f"trades: {len(result.trades)}")
    if args.trades:
        print(result.trades.to_string())
    return 0


def sweep_cmd(args) -> int:
    from .research import sweep

    universe = _universe(args)
    table = sweep(universe, universe.get(args.symbol), args.strategy, data_dir=args.data_dir)
    cols = [c for c in table.columns if c.endswith(("sharpe", "cagr", "mdd")) and "bench" not in c]
    keys = [c for c in table.columns if not c.startswith(("full_", "is_", "oos_"))]
    import pandas as pd

    with pd.option_context("display.width", 200, "display.max_rows", 200):
        print(table[keys + cols].round(3).to_string(index=False))
        bench = {c: round(float(table[c].iloc[0]), 3) for c in table.columns if "bench_sharpe" in c}
        print(f"buy-and-hold sharpe: {bench}")
    return 0


def report_cmd(args) -> int:
    from .report import write_report

    path = write_report(
        _universe(args),
        args.strategy,
        symbols=args.symbols,
        params=_params(args.param),
        data_dir=args.data_dir,
        report_dir=args.output_dir,
    )
    print(f"wrote {path}")
    return 0


def paper_run_cmd(args) -> int:
    from .data.store import update_universe
    from .paper import run_paper

    universe = _universe(args)
    if not args.no_update:
        symbols = {i.symbol for i in universe.paper_instruments}
        symbols |= {i.tracks for i in universe.paper_instruments if i.tracks}
        update_universe(universe, sorted(symbols), data_dir=args.data_dir)
    lines = run_paper(universe, data_dir=args.data_dir, db_path=args.db)
    total = 0.0
    for line in lines:
        total += line.value
        detail = ""
        if "distance" in line.detail:
            detail = f"close vs MA {line.detail['distance']:+.1%}"
        print(
            f"{line.symbol:<10} {line.bar_date}  target={'hold' if line.target else 'cash':<4}  "
            f"value={line.value:>11,.2f}  {detail:<22} {line.action}"
        )
    print(f"{'total':<10} {total:,.2f}")
    return 0


def paper_status_cmd(args) -> int:
    from .paper import DEFAULT_DB, load_ledger, nav_history

    db = args.db or DEFAULT_DB
    ledger = load_ledger(db)
    if ledger["nav"].empty:
        print("no paper-trading runs yet; run `finance-lab quant paper run`")
        return 0
    print(nav_history(db).round(2).to_string())
    fills = ledger["fills"]
    print(f"\nfills: {len(fills)}")
    if len(fills):
        print(
            fills.tail(args.last)[
                ["symbol", "signal_date", "fill_date", "side", "price"]
            ].to_string(index=False)
        )
    return 0


def register(subparsers: argparse._SubParsersAction) -> None:
    quant = subparsers.add_parser("quant", help="Medium/long-term quant research (needs .[quant])")
    quant.add_argument("--universe", default="config/quant_universe.yaml")
    quant.add_argument("--data-dir", default="data/quant")
    sub = quant.add_subparsers(dest="quant_command", required=True)

    data = sub.add_parser("data", help="Download and check daily bars")
    data_sub = data.add_subparsers(dest="data_command", required=True)
    update = data_sub.add_parser("update", help="Download or incrementally refresh bars")
    update.add_argument("--symbols", nargs="+")
    update.add_argument("--full", action="store_true", help="Re-download everything")
    update.set_defaults(func=data_update_cmd)
    check = data_sub.add_parser("check", help="Run data-quality checks")
    check.set_defaults(func=data_check_cmd)

    from .data.extra import DATASETS

    extra = sub.add_parser(
        "extra", help="Factor inputs: sentiment, valuation, fundamentals, funding"
    )
    extra_sub = extra.add_subparsers(dest="extra_command", required=True)
    eupd = extra_sub.add_parser("update", help="Download or refresh extra datasets")
    eupd.add_argument("--datasets", nargs="+", choices=DATASETS, help="Default: all")
    eupd.add_argument(
        "--symbols", nargs="+", help="Stocks for the per-stock datasets (default: index members)"
    )
    eupd.add_argument(
        "--pause", type=float, default=1.0, help="Seconds between requests to one source"
    )
    eupd.set_defaults(func=extra_update_cmd)
    estat = extra_sub.add_parser("status", help="List stored extra datasets")
    estat.set_defaults(func=extra_status_cmd)

    from .strategies import STRATEGIES

    bt = sub.add_parser("backtest", help="Backtest one strategy on one symbol")
    bt.add_argument("symbol")
    bt.add_argument("--strategy", choices=sorted(STRATEGIES), default="ma")
    bt.add_argument("--param", action="append", help="Strategy parameter, e.g. window=150")
    bt.add_argument("--start")
    bt.add_argument("--end")
    bt.add_argument("--trades", action="store_true", help="Print every trade")
    bt.set_defaults(func=backtest_cmd)

    sw = sub.add_parser("sweep", help="Parameter grid on in-sample / out-of-sample windows")
    sw.add_argument("symbol")
    sw.add_argument("--strategy", choices=sorted(STRATEGIES), default="ma")
    sw.set_defaults(func=sweep_cmd)

    rep = sub.add_parser("report", help="Write a Markdown backtest report with charts")
    rep.add_argument("--strategy", choices=sorted(STRATEGIES), default="ma")
    rep.add_argument("--symbols", nargs="+")
    rep.add_argument("--param", action="append")
    rep.add_argument("--output-dir", default="reports/quant")
    rep.set_defaults(func=report_cmd)

    paper = sub.add_parser("paper", help="Paper trading (no real orders)")
    paper_sub = paper.add_subparsers(dest="paper_command", required=True)
    prun = paper_sub.add_parser("run", help="Update data, fill pending signals, record new ones")
    prun.add_argument("--no-update", action="store_true", help="Skip the data download")
    prun.add_argument("--db")
    prun.set_defaults(func=paper_run_cmd)
    pstat = paper_sub.add_parser("status", help="Show NAV history and recent fills")
    pstat.add_argument("--db")
    pstat.add_argument("--last", type=int, default=10)
    pstat.set_defaults(func=paper_status_cmd)
