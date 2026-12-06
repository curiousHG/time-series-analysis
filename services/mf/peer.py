"""Peer-relative fund scoring: category ranks, scorecard pillars, AMC success rates, luck-vs-skill and persistence."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import polars as pl
from scipy import stats

from services.mf.benchmark_returns import benchmark_total_returns
from services.mf.flows import aggregate_flows, load_scheme_flows, trailing_flow_summary
from services.mf.metrics import nav_series, on_fund_calendar

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

MIN_PEERS = 5
MIN_HISTORY_DAYS = 756
SIZE_FLAG_GROUPS = ("Small Cap Fund", "Mid Cap Fund")
SIZE_FLAG_QUANTILE = 0.9
CLOSET_R2 = 0.97

PEER_GROUP_ALIASES: dict[str, str] = {
    "ELSS- Tax Saver Fund": "ELSS",
    "Balanced Advantage Fund/ Dynamic Asset Allocation": "Balanced Advantage",
    "Dynamic Asset Allocation or Balanced Advantage": "Balanced Advantage",
    "Multi Asset Allocation Fund": "Multi Asset Allocation",
    "Equity Savings Fund": "Equity Savings",
    "Childrens' Fund": "Children's Fund",
    "Banking and PSU Fund": "Banking and PSU Debt Fund",
    "Fund of Funds (Domestic)": "FoF Domestic",
    "Fund of Funds investing overseas": "FoF Overseas",
    "Sectoral Fund": "Sectoral/Thematic",
    "Thematic Fund": "Sectoral/Thematic",
    "Sectoral/ Thematic": "Sectoral/Thematic",
    "Ultra Short Term Fund": "Ultra Short Duration",
    "Ultra Short Duration Fund": "Ultra Short Duration",
    "Short Term Fund": "Short Duration",
    "Short Duration Fund": "Short Duration",
    "Medium Term Fund": "Medium Duration",
    "Medium Duration Fund": "Medium Duration",
    "Floater Fund": "Floater",
    "Floating Interest Rates Fund": "Floater",
    "Other ETF": "Other ETFs",
}
UNSCORED_CATEGORIES = frozenset({"Index", "ETF", "Fund of Funds", "Other"})


def peer_group(sub_category: str | None) -> str | None:
    """Normalised peer-group label for an AMFI sub-category (None when blank)."""
    if sub_category is None:
        return None
    label = sub_category.strip()
    if not label:
        return None
    return PEER_GROUP_ALIASES.get(label, label)


def with_peer_group(df: pl.DataFrame) -> pl.DataFrame:
    """Add `peer_group` and `is_peer_row` (Direct + Growth + known peer group) so each fund is ranked once."""
    group = (
        pl.col("sub_category")
        .str.strip_chars()
        .replace(PEER_GROUP_ALIASES)
        .pipe(lambda c: pl.when(c == "").then(None).otherwise(c))
        .alias("peer_group")
    )
    return df.with_columns(group).with_columns(
        ((pl.col("plan") == "Direct") & (pl.col("option") == "Growth") & pl.col("peer_group").is_not_null())
        .fill_null(False)
        .alias("is_peer_row")
    )


def _ensure_peer_columns(df: pl.DataFrame) -> pl.DataFrame:
    if "peer_group" in df.columns and "is_peer_row" in df.columns:
        return df
    return with_peer_group(df)


def _num(df: pl.DataFrame, name: str) -> pl.Expr:
    if name in df.columns:
        return pl.col(name).cast(pl.Float64).fill_nan(None)
    return pl.lit(None, dtype=pl.Float64)


def _percentile_exprs(valid: pl.Expr, values: pl.Expr, higher_is_better: bool, by: str) -> pl.Expr:
    masked = pl.when(valid).then(values)
    count = valid.cast(pl.Int64).sum().over(by)
    rank = masked.rank(method="average", descending=not higher_is_better).over(by)
    pct = 100.0 * (rank - 1.0) / (count - 1).cast(pl.Float64)
    return pl.when(valid & (count >= MIN_PEERS)).then(pct)


def add_category_ranks(df: pl.DataFrame, cols: Mapping[str, bool]) -> pl.DataFrame:
    """Add `<col>_pct` in [0, 100] (100 = best) among Direct-Growth peers of each peer group; null if < MIN_PEERS."""
    out = _ensure_peer_columns(df)
    exprs = []
    for col, higher_is_better in cols.items():
        values = _num(out, col)
        valid = pl.col("is_peer_row") & values.is_not_null()
        exprs.append(_percentile_exprs(valid, values, higher_is_better, "peer_group").alias(f"{col}_pct"))
    return out.with_columns(exprs)


@dataclass(frozen=True, slots=True)
class ScoreWeights:
    """Pillar weights for the fund score; `normalised()` rescales them to sum to 1."""

    price: float = 0.30
    process: float = 0.40
    reliability: float = 0.20
    parent: float = 0.10

    def normalised(self) -> ScoreWeights:
        total = self.price + self.process + self.reliability + self.parent
        if total <= 0:
            raise ValueError("score weights must have a positive sum")
        return ScoreWeights(self.price / total, self.process / total, self.reliability / total, self.parent / total)


_EMPTY_RATES = {"fund_house": pl.Utf8, "n_funds": pl.UInt32, "n_beat": pl.UInt32, "success_rate": pl.Float64}


def amc_success_rates(df: pl.DataFrame, min_funds: int = 3) -> pl.DataFrame:
    """Per fund house: scored peer funds with a benchmark, how many beat it over 3Y, and the success rate."""
    base = _ensure_peer_columns(df)
    if "benchmark_symbol" not in base.columns or "excess_3y" not in base.columns:
        return pl.DataFrame(schema=_EMPTY_RATES)
    excess = _num(base, "excess_3y")
    return (
        base.filter(
            pl.col("is_peer_row")
            & pl.col("benchmark_symbol").is_not_null()
            & excess.is_not_null()
            & ~pl.col("category").is_in(list(UNSCORED_CATEGORIES))
            & pl.col("fund_house").is_not_null()
        )
        .group_by("fund_house")
        .agg(
            pl.len().alias("n_funds"),
            (excess > 0).sum().alias("n_beat"),
        )
        .with_columns(
            pl.when(pl.col("n_funds") >= min_funds)
            .then(pl.col("n_beat") / pl.col("n_funds"))
            .otherwise(None)
            .cast(pl.Float64)
            .alias("success_rate")
        )
        .sort("fund_house")
    )


def _parent_percentiles(rates: pl.DataFrame) -> pl.DataFrame:
    rated = rates.filter(pl.col("success_rate").is_not_null())
    if rated.height < MIN_PEERS:
        return rated.select("fund_house", pl.lit(None, dtype=pl.Float64).alias("parent_pct"))
    return rated.select(
        "fund_house",
        (100.0 * (pl.col("success_rate").rank(method="average") - 1.0) / (rated.height - 1)).alias("parent_pct"),
    )


def fund_scorecard(df: pl.DataFrame, weights: ScoreWeights = ScoreWeights()) -> pl.DataFrame:
    """Add pillar percentiles, the blended `score` (0-100) and caveat flags to a screener frame."""
    w = weights.normalised()
    base = _ensure_peer_columns(df)
    gross = [name for name in ("gross_ir_5y", "gross_ir_3y") if name in base.columns]
    process_ir = (
        pl.coalesce([pl.col(n).cast(pl.Float64).fill_nan(None) for n in gross])
        if gross
        else pl.lit(None, dtype=pl.Float64)
    )
    base = base.with_columns(process_ir.alias("process_ir"))
    ranked = add_category_ranks(
        base,
        {
            "expense_ratio": False,
            "process_ir": True,
            "style_alpha_t_3y": True,
            "beat_rate_1y_windows": True,
            "down_capture_3y": False,
        },
    ).rename({"expense_ratio_pct": "price_pct", "process_ir_pct": "process_pct"})
    ranked = ranked.with_columns(
        pl.mean_horizontal("style_alpha_t_3y_pct", "beat_rate_1y_windows_pct", "down_capture_3y_pct").alias(
            "reliability_pct"
        )
    ).drop("style_alpha_t_3y_pct", "beat_rate_1y_windows_pct", "down_capture_3y_pct")
    parents = _parent_percentiles(amc_success_rates(ranked))
    ranked = ranked.join(parents, on="fund_house", how="left")

    pillars = {"price_pct": w.price, "process_pct": w.process, "reliability_pct": w.reliability, "parent_pct": w.parent}
    numerator = pl.sum_horizontal(
        [pl.when(pl.col(c).is_not_null()).then(pl.col(c) * weight).otherwise(0.0) for c, weight in pillars.items()]
    )
    denominator = pl.sum_horizontal(
        [pl.when(pl.col(c).is_not_null()).then(weight).otherwise(0.0) for c, weight in pillars.items()]
    )
    history = _num(ranked, "history_days")
    eligible = (
        pl.col("is_peer_row")
        & (history >= MIN_HISTORY_DAYS)
        & pl.col("price_pct").is_not_null()
        & pl.col("process_pct").is_not_null()
        & ~pl.col("category").is_in(list(UNSCORED_CATEGORIES))
        & (denominator > 0)
    ).fill_null(False)
    aum = _num(ranked, "aum_crores")
    size_cutoff = (
        pl.when(pl.col("is_peer_row")).then(aum).quantile(SIZE_FLAG_QUANTILE, interpolation="linear").over("peer_group")
    )
    return ranked.with_columns(
        pl.when(eligible).then(numerator / denominator).alias("score"),
        (
            (_num(ranked, "style_r2_3y") > CLOSET_R2)
            & (_num(ranked, "style_alpha_3y") <= 0)
            & ~pl.col("category").is_in(list(UNSCORED_CATEGORIES))
        )
        .fill_null(False)
        .alias("flag_closet_indexer"),
        (pl.col("peer_group").is_in(list(SIZE_FLAG_GROUPS)) & (aum >= size_cutoff)).fill_null(False).alias("flag_size"),
        (pl.col("benchmark_basis") == "price").fill_null(False).alias("flag_price_basis")
        if "benchmark_basis" in ranked.columns
        else pl.lit(False).alias("flag_price_basis"),
    )


def category_scoreboard(df: pl.DataFrame) -> pl.DataFrame:
    """One row per peer group with enough Direct-Growth funds: share beating the benchmark and median stats."""
    base = _ensure_peer_columns(df)
    excess3 = _num(base, "excess_3y")
    excess5 = _num(base, "excess_5y")
    n5 = excess5.is_not_null().sum()
    return (
        base.filter(pl.col("is_peer_row") & excess3.is_not_null())
        .group_by("peer_group")
        .agg(
            pl.len().alias("n_funds"),
            (excess3 > 0).mean().alias("pct_beat_3y"),
            n5.alias("n_5y"),
            ((excess5 > 0).sum() / n5).alias("pct_beat_5y"),
            excess3.median().alias("median_excess_3y"),
            (excess3.quantile(0.75, interpolation="linear") - excess3.quantile(0.25, interpolation="linear")).alias(
                "iqr_excess_3y"
            ),
            _num(base, "ir_3y").median().alias("median_ir_3y"),
            _num(base, "expense_ratio").median().alias("median_ter"),
        )
        .filter(pl.col("n_funds") >= MIN_PEERS)
        .with_columns(pl.when(pl.col("n_5y") >= MIN_PEERS).then(pl.col("pct_beat_5y")).alias("pct_beat_5y"))
        .sort(["n_funds", "peer_group"], descending=[True, False])
    )


@dataclass(frozen=True, slots=True)
class LuckVsSkill:
    """How many funds clear a t-stat bar versus how many pure chance would, plus Benjamini-Hochberg discoveries."""

    n: int
    observed: int
    expected: float
    bh_discoveries: int
    q: float
    threshold: float


def luck_vs_skill(t_stats: Iterable[float | None], *, threshold: float = 1.96, q: float = 0.10) -> LuckVsSkill:
    """Compare funds with t > threshold against the null expectation and a BH false-discovery-rate cut at `q`."""
    values = np.array([t for t in t_stats if t is not None and not math.isnan(t)], dtype=float)
    n = int(values.size)
    observed = int((values > threshold).sum())
    expected = n * float(stats.norm.sf(threshold))
    discoveries = 0
    if n:
        p_sorted = np.sort(stats.norm.sf(values))
        passing = np.nonzero(p_sorted <= np.arange(1, n + 1) * q / n)[0]
        discoveries = int(passing[-1]) + 1 if passing.size else 0
    return LuckVsSkill(n=n, observed=observed, expected=expected, bh_discoveries=discoveries, q=q, threshold=threshold)


@dataclass(frozen=True, slots=True)
class FeeFit:
    """OLS of 3Y excess return (pp) on TER (percent); slope is pp/yr of excess return per +1pp of TER."""

    n: int
    slope: float
    intercept: float
    r2: float
    p_value: float


def fee_alpha_fit(df: pl.DataFrame) -> FeeFit | None:
    """Fit excess_3y*100 on expense_ratio; None with fewer than MIN_PEERS points or a constant TER."""
    if "excess_3y" not in df.columns or "expense_ratio" not in df.columns:
        return None
    pairs = df.select(
        (pl.col("expense_ratio").cast(pl.Float64).fill_nan(None)).alias("x"),
        (pl.col("excess_3y").cast(pl.Float64).fill_nan(None) * 100.0).alias("y"),
    ).drop_nulls()
    if pairs.height < MIN_PEERS:
        return None
    x = pairs["x"].to_numpy()
    y = pairs["y"].to_numpy()
    if np.ptp(x) == 0:
        return None
    fit = stats.linregress(x, y)
    return FeeFit(
        n=pairs.height,
        slope=float(fit.slope),
        intercept=float(fit.intercept),
        r2=float(fit.rvalue**2),
        p_value=float(fit.pvalue),
    )


@dataclass(frozen=True, slots=True)
class Persistence:
    """Year-to-year quartile transition table (quartile 1 = best) pooled over consecutive calendar years.

    `years` holds the starting year of each pooled transition; `n_pairs` is how many transitions were pooled.
    """

    counts: tuple[tuple[int, ...], ...]
    probs: tuple[tuple[float, ...], ...]
    chi2: float
    p_value: float
    n_pairs: int
    years: tuple[int, ...]
    stay_top: float


def _quartiles(values: pd.Series) -> pd.Series:
    ranks = values.rank(method="first", ascending=False)
    return pd.qcut(ranks, 4, labels=[1, 2, 3, 4]).astype(int)


def quartile_transitions(excess_by_year: pd.DataFrame, *, min_funds: int = 8) -> Persistence | None:
    """Pool quartile-to-quartile moves of funds across consecutive years of a fund x year excess-return panel."""
    panel = excess_by_year.copy()
    panel.columns = [int(c) for c in panel.columns]
    counts = np.zeros((4, 4), dtype=int)
    used: list[int] = []
    for year in sorted(panel.columns):
        if year + 1 not in panel.columns:
            continue
        both = panel[[year, year + 1]].dropna()
        if len(both) < max(min_funds, 4):
            continue
        before = _quartiles(both[year])
        after = _quartiles(both[year + 1])
        for i, j in zip(before, after, strict=True):
            counts[i - 1, j - 1] += 1
        used.append(year)
    if not used:
        return None
    row_totals = counts.sum(axis=1, keepdims=True)
    probs = np.divide(counts, row_totals, out=np.zeros(counts.shape, dtype=float), where=row_totals > 0)
    try:
        chi2, p_value = (float(v) for v in stats.chi2_contingency(counts)[:2])
    except ValueError:
        chi2, p_value = math.nan, math.nan
    return Persistence(
        counts=tuple(tuple(int(v) for v in row) for row in counts),
        probs=tuple(tuple(float(v) for v in row) for row in probs),
        chi2=chi2,
        p_value=p_value,
        n_pairs=len(used),
        years=tuple(used),
        stay_top=float(probs[0, 0]),
    )


def _compound(returns: pd.Series, years: pd.Index) -> pd.Series:
    return (1.0 + returns).groupby(years).prod() - 1.0


def calendar_year_excess(nav: pd.Series, bench_daily_returns: pd.Series) -> pd.Series:
    """Fund minus benchmark return per full calendar year (index = int year), on the fund's own NAV dates."""
    if nav.empty:
        return pd.Series(dtype=float)
    bench = on_fund_calendar(bench_daily_returns, nav.index)
    fund = nav.pct_change().dropna()
    joined = pd.concat({"fund": fund, "bench": bench}, axis=1, join="inner").dropna()
    if joined.empty:
        return pd.Series(dtype=float)
    years = pd.Index(joined.index.year)
    fund_year = _compound(joined["fund"], years)
    bench_year = _compound(joined["bench"], years)
    latest = nav.index.max().year
    complete = [
        int(y)
        for y in fund_year.index
        if y < latest and ((nav.index.year == y) & (nav.index.day <= 10) & (nav.index.month == 1)).any()
    ]
    excess = (fund_year - bench_year).loc[complete]
    excess.index = excess.index.astype(int)
    return excess.astype(float)


def persistence_matrix(scheme_names: Sequence[str], benchmark_symbol: str, *, min_funds: int = 8) -> Persistence | None:
    """Quartile persistence for funds against one benchmark, loading NAVs and benchmark returns from the DB."""
    bench, _ = benchmark_total_returns(benchmark_symbol)
    per_fund: dict[str, pd.Series] = {}
    for name in scheme_names:
        nav = nav_series(name)
        if nav.empty:
            continue
        per_fund[name] = calendar_year_excess(nav, bench)
    if not per_fund:
        return None
    return quartile_transitions(pd.DataFrame(per_fund).T, min_funds=min_funds)


def family_flows(scheme_codes: Iterable[int] | None = None, *, periods: int = 4) -> pl.DataFrame:
    """Trailing net flows per fund family from stored AMFI average AUM."""
    flows = aggregate_flows(load_scheme_flows(scheme_codes), by="family")
    return trailing_flow_summary(flows, by="family", periods=periods)
