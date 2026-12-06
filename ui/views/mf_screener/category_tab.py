"""Category lens tab: how one SEBI peer group behaves against its benchmark, fees, style and money flows."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
import polars as pl
import streamlit as st

from services.mf.peer import MIN_PEERS, category_scoreboard, fee_alpha_fit, luck_vs_skill
from ui.charts.mf_evidence import (
    excess_distribution,
    fee_vs_excess,
    flows_bars,
    persistence_heatmap,
    r2_vs_alpha,
)
from ui.components.metric_tiles import Kpi, render_kpi_row
from ui.state.loaders import (
    get_short_names,
    load_peer_group_flows_cached,
    load_persistence_cached,
)
from ui.views.mf_screener.common import method_expander, peer_rows
from ui.views.mf_screener.holdings import held_scheme_names

if TYPE_CHECKING:
    from services.mf.peer import LuckVsSkill

__all__ = ["render"]

MIN_HISTORY_DAYS = 756
PREFERRED_GROUPS = ("Flexi Cap Fund", "Large Cap Fund", "Mid Cap Fund", "Small Cap Fund")
FLOW_QUARTERS = 12

_METHOD = """
Everything here uses Direct-Growth funds of the chosen SEBI peer group, compared with the total-return index of
the group's benchmark, so each fund counts once and dividends are included on both sides.

**Do winners keep winning?** Funds are ranked into quartiles each calendar year by excess return; the table shows
where last year's quartile ends up next year. A chi-squared test asks whether the pattern differs from chance.
**Do fees cost returns?** A straight-line fit of 3Y excess return on TER. **Style or skill?** Each fund is
regressed on factor indices; R² is how much they explain and the selection alpha t-stat is how distinguishable
the leftover is from luck. **Skill vs luck** counts funds with t above 1.96 against the number chance alone would
produce; the Benjamini-Hochberg count controls for testing many funds at once.

Survivorship caveat: only funds still running are in the data, so the share beating the index is flattering.
"""


def _peer_group_options(peers: pl.DataFrame) -> list[str]:
    """Peer groups with scored funds first (largest first), then unscored groups such as index funds."""
    scored = pl.col("score").is_not_null().any() if "score" in peers.columns else pl.lit(False)
    counts = (
        peers.filter(pl.col("peer_group").is_not_null())
        .group_by("peer_group")
        .agg(pl.len().alias("len"), scored.alias("scored"))
        .sort(["scored", "len", "peer_group"], descending=[True, True, False])
    )
    return counts["peer_group"].to_list()


def _numeric(group: pl.DataFrame, name: str) -> pl.Series:
    if name not in group.columns:
        return pl.Series(name, [], dtype=pl.Float64)
    return group[name].cast(pl.Float64).fill_nan(None)


def _skill_text(luck: LuckVsSkill) -> str | None:
    if luck.n == 0:
        return None
    return f"{luck.observed} vs {luck.expected:.1f} by chance"


def _kpis(group: pl.DataFrame) -> list[Kpi]:
    board = category_scoreboard(group)
    row = board.row(0, named=True) if board.height else {}
    ter = _numeric(group, "expense_ratio").drop_nulls().median()
    excess = _numeric(group, "excess_3y").drop_nulls()
    luck = luck_vs_skill(_numeric(group, "style_alpha_t_3y").drop_nulls().to_list())
    return [
        Kpi("Funds", f"{group.height:,}"),
        Kpi("Beat TRI 3Y", row.get("pct_beat_3y"), fmt="pct_unsigned"),
        Kpi("Beat TRI 5Y", row.get("pct_beat_5y"), fmt="pct_unsigned"),
        Kpi("Median excess 3Y", float(excess.median()) if len(excess) else None, fmt="pct"),
        Kpi("Median TER %", f"{ter:.2f}%" if ter is not None else None),
        Kpi(
            "Skill vs luck",
            _skill_text(luck),
            help=(
                f"Funds with a selection-alpha t-stat above {luck.threshold}, against how many chance alone "
                f"would produce. {luck.bh_discoveries} survive a Benjamini-Hochberg false-discovery cut at "
                f"{luck.q:.0%}, which corrects for testing many funds at once."
            ),
        ),
    ]


def _chart_header(title: str, how_to_read: str) -> None:
    st.subheader(title)
    st.caption(how_to_read)


def _excess_chart(group: pl.DataFrame, labels: dict[str, str], held: set[str]) -> None:
    _chart_header(
        "Excess return vs the index",
        "Each dot is a fund's annualised return minus its benchmark TRI; above the line beats the index.",
    )
    frames = []
    for horizon, column in (("3Y", "excess_3y"), ("5Y", "excess_5y")):
        sub = group.select("scheme_name", _numeric(group, column).alias("excess")).drop_nulls()
        frames.append(
            pd.DataFrame(
                {
                    "label": sub["scheme_name"].map_elements(labels.get, return_dtype=pl.Utf8).to_list(),
                    "horizon": horizon,
                    "excess": sub["excess"].to_list(),
                }
            )
        )
    points = pd.concat(frames, ignore_index=True)
    if len(points) < MIN_PEERS:
        st.info("Too few funds with benchmark-relative history in this group.")
        return
    highlight = [labels[n] for n in group["scheme_name"].to_list() if n in held]
    st.plotly_chart(excess_distribution(points, highlight), width="stretch")


def _most_common(series: pl.Series) -> str | None:
    values = series.drop_nulls()
    if values.is_empty():
        return None
    return values.value_counts(sort=True)[values.name][0]


def _persistence_chart(group: pl.DataFrame) -> None:
    _chart_header(
        "Do winners keep winning?",
        "Rows are this year's quartile (Q1 best), columns next year's; flat 25% cells would mean no persistence.",
    )
    names = group.filter(_numeric(group, "history_days") >= MIN_HISTORY_DAYS)["scheme_name"].to_list()
    benchmark = _most_common(group["benchmark_symbol"]) if "benchmark_symbol" in group.columns else None
    if benchmark is None or len(names) < MIN_PEERS:
        st.info("Not enough funds with 3+ years of history and a benchmark.")
        return
    result = load_persistence_cached(tuple(names), benchmark)
    if result is None:
        st.info("Not enough consecutive calendar years of history to measure persistence.")
        return
    st.plotly_chart(persistence_heatmap(result.probs, result.counts), width="stretch")
    st.caption(
        f"Top-quartile funds stayed top-quartile {result.stay_top:.0%} of the time (25% = no persistence). "
        f"Chi-squared {_fmt_p(result.p_value)}, {result.n_pairs} year pairs pooled."
    )


def _fee_chart(group: pl.DataFrame, labels: dict[str, str], held: set[str]) -> None:
    _chart_header(
        "Do fees cost returns?",
        "Each dot is a fund; the line is the best straight-line fit of 3Y excess return on TER.",
    )
    frame = group.select(
        "scheme_name",
        _numeric(group, "expense_ratio").alias("ter"),
        _numeric(group, "excess_3y").alias("excess"),
    ).drop_nulls()
    if frame.height < MIN_PEERS:
        st.info("Too few funds with both TER and 3Y excess return.")
        return
    fit = fee_alpha_fit(group)
    points = pd.DataFrame(
        {
            "label": [labels[n] for n in frame["scheme_name"]],
            "ter": frame["ter"].to_list(),
            "excess": frame["excess"].to_list(),
            "held": [n in held for n in frame["scheme_name"]],
        }
    )
    slope = fit.slope if fit else None
    st.plotly_chart(fee_vs_excess(points, slope, fit.intercept if fit else None), width="stretch")
    if fit:
        st.caption(
            f"Each +1% of TER goes with {fit.slope:+.2f}% a year of excess return ({_fmt_p(fit.p_value)}, n = {fit.n})."
        )


def _style_chart(group: pl.DataFrame, labels: dict[str, str], held: set[str]) -> None:
    _chart_header(
        "Style or skill?",
        "Far right means the fund is mostly explained by factor indices; high up means return beyond them.",
    )
    frame = group.select(
        "scheme_name",
        _numeric(group, "style_r2_3y").alias("r2"),
        _numeric(group, "style_alpha_3y").alias("alpha"),
        _numeric(group, "style_alpha_t_3y").alias("t"),
    ).drop_nulls(["r2", "alpha"])
    if frame.height < MIN_PEERS:
        st.info("Too few funds with a factor-style fit in this group.")
        return
    points = pd.DataFrame(
        {
            "label": [labels[n] for n in frame["scheme_name"]],
            "r2": frame["r2"].to_list(),
            "alpha": frame["alpha"].to_list(),
            "t": frame["t"].fill_null(float("nan")).to_list(),
            "held": [n in held for n in frame["scheme_name"]],
        }
    )
    st.plotly_chart(r2_vs_alpha(points), width="stretch")


def _flows_chart(scorecard: pl.DataFrame, peer_group: str) -> None:
    _chart_header(
        "Money flows",
        "Quarterly net flow into every plan of the group, estimated from AMFI average AUM and NAV changes.",
    )
    codes = scorecard.filter(pl.col("peer_group") == peer_group)["scheme_code"].to_list()
    flows = load_peer_group_flows_cached(tuple(sorted(int(c) for c in codes)))
    if flows.is_empty():
        st.info("No AMFI AUM history stored for this group yet.")
        return
    recent = flows.tail(FLOW_QUARTERS).select("period_end", "flow_cr").to_pandas()
    st.plotly_chart(flows_bars(recent), width="stretch")


def _fmt_p(p_value: float) -> str:
    if p_value != p_value:
        return "p not available"
    return "p < 0.001" if p_value < 0.001 else f"p = {p_value:.3f}"


def _as_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _ranked_table(group: pl.DataFrame, labels: dict[str, str]) -> None:
    st.subheader("Ranked funds")
    ranked = group.sort("score", descending=True, nulls_last=True) if "score" in group.columns else group
    pdf = ranked.to_pandas()
    flag = pdf["flag_closet_indexer"].map(lambda v: "Closet indexer" if bool(v) else "")
    size = pdf["flag_size"].map(lambda v: "Oversized" if bool(v) else "")
    table = pd.DataFrame(
        {
            "Fund": pdf["scheme_name"].map(labels),
            "Score": _as_float(pdf["score"]),
            "Price": _as_float(pdf["price_pct"]),
            "Process": _as_float(pdf["process_pct"]),
            "Reliability": _as_float(pdf["reliability_pct"]),
            "Parent": _as_float(pdf["parent_pct"]),
            "TER %": _as_float(pdf["expense_ratio"]),
            "3Y excess %": _as_float(pdf["excess_3y"]) * 100,
            "5Y excess %": _as_float(pdf["excess_5y"]) * 100,
            "3Y gross IR": _as_float(pdf["gross_ir_3y"]),
            "Selection alpha t": _as_float(pdf["style_alpha_t_3y"]),
            "Style R²": _as_float(pdf["style_r2_3y"]),
            "Flags": (flag + " " + size).str.strip(),
        }
    )
    st.dataframe(table.round(2), hide_index=True, width="stretch")


def render(filtered: pl.DataFrame, scorecard: pl.DataFrame) -> None:
    peers = peer_rows(filtered)
    options = _peer_group_options(peers)
    if not options:
        st.info("No Direct-Growth peer funds in the filtered set. Widen the filters (Plan = Direct, Option = Growth).")
        method_expander(_METHOD)
        return

    default = next((options.index(g) for g in PREFERRED_GROUPS if g in options), 0)
    peer_group = st.selectbox("Peer group", options, index=default, key="screener_category_group")
    group = peers.filter(pl.col("peer_group") == peer_group)
    names = group["scheme_name"].to_list()
    labels = get_short_names(tuple(names))
    held = set(held_scheme_names())

    render_kpi_row(_kpis(group))
    _excess_chart(group, labels, held)
    _persistence_chart(group)
    _fee_chart(group, labels, held)
    _style_chart(group, labels, held)
    _flows_chart(scorecard, peer_group)
    _ranked_table(group, labels)
    method_expander(_METHOD)
