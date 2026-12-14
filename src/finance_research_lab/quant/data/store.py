"""Local Parquet storage, incremental updates and data-quality checks."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ..universe import Instrument, Universe
from . import BAR_COLUMNS

logger = logging.getLogger(__name__)

DEFAULT_DATA_DIR = Path("data/quant")
OVERLAP_DAYS = 14


def bars_path(symbol: str, data_dir: str | Path = DEFAULT_DATA_DIR) -> Path:
    safe = symbol.upper().replace("/", "-").replace(".", "_")
    return Path(data_dir) / "bars" / f"{safe}.parquet"


def read_raw_bars(symbol: str, data_dir: str | Path = DEFAULT_DATA_DIR) -> pd.DataFrame:
    path = bars_path(symbol, data_dir)
    if not path.exists():
        return pd.DataFrame(columns=BAR_COLUMNS)
    return pd.read_parquet(path)


def write_raw_bars(symbol: str, frame: pd.DataFrame, data_dir: str | Path = DEFAULT_DATA_DIR) -> Path:
    path = bars_path(symbol, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    frame[BAR_COLUMNS].to_parquet(tmp, index=False)
    tmp.replace(path)
    return path


def adjust(frame: pd.DataFrame) -> pd.DataFrame:
    """Stored (unadjusted) bars -> back-adjusted OHLC indexed by date."""

    if frame.empty:
        raise ValueError("no bars")
    out = frame.copy()
    for col in ["open", "high", "low", "close"]:
        out[col] = out[col] * out["adj_factor"]
    out["raw_close"] = frame["close"]
    return out.set_index(pd.DatetimeIndex(out["date"], name="date")).drop(columns=["date"])


def load_bars(
    symbol: str, data_dir: str | Path = DEFAULT_DATA_DIR, *, tracks: str | None = None
) -> pd.DataFrame:
    """Back-adjusted daily bars for ``symbol`` (run ``finance-lab quant data update`` first).

    With ``tracks`` (the ETF's index), adjustment factors are reconciled against the index.
    """

    frame = read_raw_bars(symbol, data_dir)
    if frame.empty:
        raise FileNotFoundError(
            f"no local data for {symbol}; run `finance-lab quant data update --symbols {symbol}`"
        )
    if tracks:
        frame, _ = reconcile(frame, read_raw_bars(tracks, data_dir))
    return adjust(frame)


def load_instrument(inst: Instrument, data_dir: str | Path = DEFAULT_DATA_DIR) -> pd.DataFrame:
    return load_bars(inst.symbol, data_dir, tracks=inst.tracks)


RECONCILE_THRESHOLD = 0.10


@dataclass(frozen=True)
class Repair:
    date: str
    etf_return: float  # with the provider's factor
    index_return: float
    old_step: float
    new_step: float

    def describe(self) -> str:
        return (
            f"{self.date}: adjusted return {self.etf_return:+.1%} vs index {self.index_return:+.1%}; "
            f"factor step {self.old_step:.4f} -> {self.new_step:.4f}"
        )


def reconcile(
    etf: pd.DataFrame, index: pd.DataFrame, *, threshold: float = RECONCILE_THRESHOLD
) -> tuple[pd.DataFrame, list[Repair]]:
    """Repair an ETF's ``adj_factor`` using the index it tracks.

    On days where the provider-adjusted ETF return and the index return (over the same span,
    so ETF suspensions are handled) differ by more than ``threshold``, the factor step is
    replaced by the one that makes the ETF match the index that day. Normal tracking error
    stays far below the threshold, so correct dividend steps are left untouched.
    """

    if etf.empty or index.empty or len(etf) < 2:
        return etf, []
    out = etf.reset_index(drop=True).copy()
    dates = pd.to_datetime(out["date"])
    ix = index.assign(date=pd.to_datetime(index["date"])).set_index("date")["close"]
    ix = ix.reindex(ix.index.union(dates)).ffill().reindex(dates).to_numpy()
    raw = out["close"].to_numpy()
    factor = out["adj_factor"].to_numpy(dtype=float)
    steps = factor[1:] / factor[:-1]
    repairs: list[Repair] = []
    for i in range(1, len(out)):
        if not (ix[i] > 0 and ix[i - 1] > 0):
            continue
        raw_ret = raw[i] / raw[i - 1]
        adj_ret = raw_ret * steps[i - 1] - 1.0
        ix_ret = ix[i] / ix[i - 1] - 1.0
        if abs(adj_ret - ix_ret) > threshold:
            new_step = (1.0 + ix_ret) / raw_ret
            repairs.append(
                Repair(
                    date=dates[i].strftime("%Y-%m-%d"),
                    etf_return=float(adj_ret),
                    index_return=float(ix_ret),
                    old_step=float(steps[i - 1]),
                    new_step=float(new_step),
                )
            )
            steps[i - 1] = new_step
    if repairs:
        rebuilt = [factor[0]]
        for step in steps:
            rebuilt.append(rebuilt[-1] * step)
        out["adj_factor"] = rebuilt
    return out, repairs


def merge_incremental(existing: pd.DataFrame, fresh: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    """Append ``fresh`` to ``existing``.

    Returns ``(merged, consistent)``. ``consistent`` is False when overlapping days disagree
    on close or adjustment factor (the provider rebased history), in which case the caller
    should re-download everything.
    """

    if existing.empty:
        return fresh.reset_index(drop=True), True
    if fresh.empty:
        return existing.reset_index(drop=True), True
    overlap = existing.merge(fresh, on="date", suffixes=("_old", "_new"))
    if not overlap.empty:
        for col in ["close", "adj_factor"]:
            rel = (overlap[f"{col}_old"] - overlap[f"{col}_new"]).abs() / overlap[f"{col}_old"].abs()
            if (rel > 1e-6).any():
                return existing, False
    merged = pd.concat([existing[existing["date"] < fresh["date"].min()], fresh], ignore_index=True)
    return merged.sort_values("date").reset_index(drop=True), True


@dataclass(frozen=True)
class UpdateResult:
    symbol: str
    rows: int
    added: int
    first: str
    last: str
    full_refresh: bool


def update_universe(
    universe: Universe,
    symbols: list[str] | None = None,
    *,
    data_dir: str | Path = DEFAULT_DATA_DIR,
    full: bool = False,
) -> list[UpdateResult]:
    """Download or incrementally refresh bars for the universe (or ``symbols``)."""

    targets = [universe.get(s) for s in symbols] if symbols else list(universe.instruments)
    results: list[UpdateResult] = []
    a_share = [i for i in targets if i.kind != "crypto"]
    crypto = [i for i in targets if i.kind == "crypto"]
    today = date.today().isoformat()

    if a_share:
        from .a_share import baostock_session, fetch_a_share_bars

        with baostock_session() as bs:
            for inst in a_share:
                adjusted = inst.kind != "index"
                results.append(
                    _update_one(
                        inst,
                        lambda start, inst=inst, adjusted=adjusted: fetch_a_share_bars(
                            bs, inst.symbol, start, today, adjusted=adjusted
                        ),
                        universe.start_date,
                        data_dir,
                        full,
                    )
                )
    if crypto:
        from .crypto import fetch_crypto_bars, make_exchange

        exchange = make_exchange(universe.crypto_exchange)
        for inst in crypto:
            results.append(
                _update_one(
                    inst,
                    lambda start, inst=inst: fetch_crypto_bars(exchange, inst.symbol, start),
                    universe.start_date,
                    data_dir,
                    full,
                )
            )
    return results


def _update_one(inst: Instrument, fetch, start_date: str, data_dir, full: bool) -> UpdateResult:
    existing = pd.DataFrame(columns=BAR_COLUMNS) if full else read_raw_bars(inst.symbol, data_dir)
    full_refresh = existing.empty
    if existing.empty:
        merged = fetch(start_date)
    else:
        since = (pd.Timestamp(existing["date"].max()) - timedelta(days=OVERLAP_DAYS)).strftime("%Y-%m-%d")
        merged, consistent = merge_incremental(existing, fetch(since))
        if not consistent:
            logger.warning("%s: history changed at the provider, re-downloading everything", inst.symbol)
            merged, full_refresh = fetch(start_date), True
    if merged.empty:
        raise RuntimeError(f"{inst.symbol}: provider returned no data")
    write_raw_bars(inst.symbol, merged, data_dir)
    added = len(merged) - (0 if full_refresh else len(existing))
    logger.info("%s: %d rows (%+d)", inst.symbol, len(merged), added)
    return UpdateResult(
        symbol=inst.symbol,
        rows=len(merged),
        added=added,
        first=pd.Timestamp(merged["date"].min()).strftime("%Y-%m-%d"),
        last=pd.Timestamp(merged["date"].max()).strftime("%Y-%m-%d"),
        full_refresh=full_refresh,
    )


# --- quality checks -----------------------------------------------------------------------

MAX_GAP_DAYS = {"crypto": 2, "index": 16, "etf": 16, "stock": 400}
MAX_DAILY_MOVE = {"crypto": 0.5, "index": 0.11, "etf": 0.21, "stock": 1.0}
MAX_STALE_DAYS = {"crypto": 3, "index": 7, "etf": 7, "stock": 7}


@dataclass(frozen=True)
class Issue:
    level: str  # "error" | "warn"
    message: str


def check_bars(frame: pd.DataFrame, kind: str, *, today: date | None = None) -> list[Issue]:
    """Sanity checks on stored (unadjusted) bars. Errors mean the data must not be used."""

    if frame.empty:
        return [Issue("error", "no data")]
    issues: list[Issue] = []
    dates = pd.to_datetime(frame["date"])
    if dates.duplicated().any():
        issues.append(Issue("error", f"{int(dates.duplicated().sum())} duplicate dates"))
    if not dates.is_monotonic_increasing:
        issues.append(Issue("error", "dates are not sorted"))
    prices = frame[["open", "high", "low", "close"]]
    if (prices <= 0).any().any() or prices.isna().any().any():
        issues.append(Issue("error", "missing or non-positive prices"))
    tol = 1e-6
    bad_range = (frame["high"] + tol < frame[["open", "close", "low"]].max(axis=1)) | (
        frame["low"] - tol > frame[["open", "close", "high"]].min(axis=1)
    )
    if bad_range.any():
        issues.append(Issue("warn", f"{int(bad_range.sum())} bars with open/close outside high-low"))
    if (frame["adj_factor"] <= 0).any() or frame["adj_factor"].isna().any():
        issues.append(Issue("error", "missing or non-positive adj_factor"))

    gaps = dates.diff().dt.days
    limit = MAX_GAP_DAYS.get(kind, 16)
    for idx in gaps[gaps > limit].index:
        issues.append(
            Issue("warn", f"gap of {int(gaps[idx])} days before {dates[idx]:%Y-%m-%d}")
        )

    adj_close = frame["close"] * frame["adj_factor"]
    moves = adj_close.pct_change().abs()
    move_limit = MAX_DAILY_MOVE.get(kind, 0.21)
    for idx in moves[moves > move_limit].index:
        issues.append(
            Issue("warn", f"{moves[idx]:.0%} move on {dates[idx]:%Y-%m-%d}")
        )

    stale = ((today or date.today()) - dates.iloc[-1].date()).days
    if stale > MAX_STALE_DAYS.get(kind, 7):
        issues.append(Issue("warn", f"last bar is {stale} days old ({dates.iloc[-1]:%Y-%m-%d})"))
    return issues
