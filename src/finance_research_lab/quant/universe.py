"""Universe configuration (config/quant_universe.yaml)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .backtest import Costs

DEFAULT_UNIVERSE_PATH = Path("config/quant_universe.yaml")
KINDS = {"index", "etf", "stock", "crypto"}


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    kind: str
    paper: bool = False
    # Index this ETF tracks; used to repair broken adjustment factors (see store.reconcile).
    tracks: str | None = None

    @property
    def periods_per_year(self) -> int:
        return 365 if self.kind == "crypto" else 252

    @property
    def label(self) -> str:
        return f"{self.name}（{self.symbol}）"


@dataclass(frozen=True)
class PaperConfig:
    strategy: str = "ma"
    params: dict[str, int] = field(default_factory=lambda: {"window": 200})
    init_cash: float = 100_000.0


@dataclass(frozen=True)
class Universe:
    instruments: tuple[Instrument, ...]
    costs: dict[str, Costs]
    start_date: str = "2005-01-01"
    split_date: str = "2019-01-01"
    crypto_exchange: str = "binance"
    paper: PaperConfig = field(default_factory=PaperConfig)

    def get(self, symbol: str) -> Instrument:
        for inst in self.instruments:
            if inst.symbol.upper() == symbol.upper():
                return inst
        raise KeyError(f"{symbol} is not in the universe")

    def costs_for(self, inst: Instrument) -> Costs:
        return self.costs.get(inst.kind, Costs())

    @property
    def paper_instruments(self) -> tuple[Instrument, ...]:
        return tuple(i for i in self.instruments if i.paper)


def load_universe(path: str | Path = DEFAULT_UNIVERSE_PATH) -> Universe:
    import yaml

    raw: dict[str, Any] = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    instruments = []
    for item in raw.get("instruments", []):
        kind = str(item["kind"])
        if kind not in KINDS:
            raise ValueError(f"{item['symbol']}: unknown kind {kind!r}")
        instruments.append(
            Instrument(
                symbol=str(item["symbol"]).upper(),
                name=str(item.get("name", item["symbol"])),
                kind=kind,
                paper=bool(item.get("paper", False)),
                tracks=str(item["tracks"]).upper() if item.get("tracks") else None,
            )
        )
    costs = {
        kind: Costs(fee=float(values["fee"]), slippage=float(values["slippage"]))
        for kind, values in (raw.get("costs") or {}).items()
    }
    paper_raw = raw.get("paper") or {}
    paper = PaperConfig(
        strategy=str(paper_raw.get("strategy", "ma")),
        params={k: int(v) for k, v in (paper_raw.get("params") or {"window": 200}).items()},
        init_cash=float(paper_raw.get("init_cash", 100_000)),
    )
    return Universe(
        instruments=tuple(instruments),
        costs=costs,
        start_date=str(raw.get("start_date", "2005-01-01")),
        split_date=str(raw.get("split_date", "2019-01-01")),
        crypto_exchange=str(raw.get("crypto_exchange", "binance")),
        paper=paper,
    )
