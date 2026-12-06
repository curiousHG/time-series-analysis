"""Peer ranking, scorecard, luck-vs-skill, fee fit, persistence and wiring of services.mf.peer."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import polars as pl
import pytest
from scipy import stats

from services.mf import peer
from services.mf.peer import (
    MIN_PEERS,
    ScoreWeights,
    add_category_ranks,
    amc_success_rates,
    calendar_year_excess,
    category_scoreboard,
    fee_alpha_fit,
    fund_scorecard,
    luck_vs_skill,
    peer_group,
    quartile_transitions,
    with_peer_group,
)


def _frame(rows: list[dict]) -> pl.DataFrame:
    defaults = {
        "scheme_code": 0,
        "fund_house": "AMC",
        "category": "Equity",
        "sub_category": "Large Cap Fund",
        "plan": "Direct",
        "option": "Growth",
        "history_days": 2000,
        "benchmark_symbol": "NIFTY",
        "benchmark_basis": "TRI",
        "excess_3y": 0.01,
    }
    full = [{**defaults, "scheme_code": i, **row} for i, row in enumerate(rows)]
    keys = {k for r in full for k in r}
    return pl.DataFrame({k: [r.get(k) for r in full] for k in keys}, strict=False)


def test_peer_group_aliases():
    assert peer_group("ELSS- Tax Saver Fund") == "ELSS"
    assert peer_group(" Thematic Fund ") == "Sectoral/Thematic"
    assert peer_group("Sectoral/ Thematic") == "Sectoral/Thematic"
    assert peer_group("Large Cap Fund") == "Large Cap Fund"
    assert peer_group("  ") is None
    assert peer_group(None) is None


def test_with_peer_group_flags_only_direct_growth():
    df = _frame(
        [
            {"plan": "Direct", "option": "Growth"},
            {"plan": "Regular", "option": "Growth"},
            {"plan": "Direct", "option": "IDCW"},
            {"plan": None, "option": "Growth"},
            {"sub_category": None},
        ]
    )
    out = with_peer_group(df)
    assert out["is_peer_row"].to_list() == [True, False, False, False, False]
    assert out["peer_group"].to_list()[0] == "Large Cap Fund"


def test_add_category_ranks_extremes_and_direction():
    df = _frame([{"x": float(i)} for i in range(6)])
    higher = add_category_ranks(df, {"x": True})["x_pct"].to_list()
    lower = add_category_ranks(df, {"x": False})["x_pct"].to_list()
    assert higher == [0.0, 20.0, 40.0, 60.0, 80.0, 100.0]
    assert lower == higher[::-1]


def test_add_category_ranks_ties_average():
    df = _frame([{"x": v} for v in [1.0, 2.0, 2.0, 3.0, 4.0]])
    pct = add_category_ranks(df, {"x": True})["x_pct"].to_list()
    assert pct == [0.0, 37.5, 37.5, 75.0, 100.0]


def test_add_category_ranks_small_groups_and_non_peers_null():
    small = _frame([{"x": float(i)} for i in range(MIN_PEERS - 1)])
    assert add_category_ranks(small, {"x": True})["x_pct"].null_count() == MIN_PEERS - 1
    rows = [{"x": float(i)} for i in range(6)]
    rows[0]["plan"] = "Regular"
    rows[1]["option"] = "IDCW"
    rows[2]["x"] = None
    out = add_category_ranks(_frame(rows), {"x": True})["x_pct"].to_list()
    assert out[:3] == [None, None, None]
    assert out[3:] == [None, None, None]


def test_add_category_ranks_groups_independent_and_aliases_pooled():
    rows = [{"x": float(i), "sub_category": "ELSS" if i < 3 else "ELSS- Tax Saver Fund"} for i in range(6)]
    rows += [{"x": 100.0 + i, "sub_category": "Flexi Cap Fund"} for i in range(5)]
    out = add_category_ranks(_frame(rows), {"x": True})["x_pct"].to_list()
    assert out[:6] == [0.0, 20.0, 40.0, 60.0, 80.0, 100.0]
    assert out[6:] == [0.0, 25.0, 50.0, 75.0, 100.0]


def test_score_weights_normalised():
    w = ScoreWeights(price=1, process=1, reliability=1, parent=1).normalised()
    assert (w.price, w.process, w.reliability, w.parent) == (0.25, 0.25, 0.25, 0.25)
    assert sum(vars_of(ScoreWeights().normalised())) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        ScoreWeights(0, 0, 0, 0).normalised()


def vars_of(w: ScoreWeights) -> list[float]:
    return [w.price, w.process, w.reliability, w.parent]


def _scorecard_rows(n: int = 6) -> list[dict]:
    return [
        {
            "expense_ratio": 0.5 + 0.1 * i,
            "gross_ir_3y": 1.0 - 0.1 * i,
            "aum_crores": 1000.0 * (i + 1),
            "style_r2_3y": 0.8,
            "style_alpha_3y": 0.01,
        }
        for i in range(n)
    ]


def test_fund_scorecard_best_fund_scores_highest():
    out = fund_scorecard(_frame(_scorecard_rows()))
    scores = out["score"].to_list()
    assert scores[0] == max(scores)
    assert scores[-1] == min(scores)
    assert scores[0] == pytest.approx(100.0 * 0.7 / 0.7)


def test_fund_scorecard_null_gates():
    rows = _scorecard_rows()
    rows[0]["history_days"] = 700
    rows[1]["category"] = "Index"
    rows[2]["plan"] = "Regular"
    scores = fund_scorecard(_frame(rows))["score"].to_list()
    assert scores[0] is None
    assert scores[1] is None
    assert scores[2] is None
    assert all(s is not None for s in scores[3:])


def test_fund_scorecard_renormalises_missing_pillars():
    out = fund_scorecard(_frame(_scorecard_rows()))
    row = out.row(1, named=True)
    expected = (0.3 * row["price_pct"] + 0.4 * row["process_pct"]) / 0.7
    assert row["reliability_pct"] is None
    assert row["parent_pct"] is None
    assert row["score"] == pytest.approx(expected)
    assert row["price_pct"] == pytest.approx(80.0)


def test_fund_scorecard_with_reliability_and_parent():
    rows = _scorecard_rows()
    for i, r in enumerate(rows):
        r["style_alpha_t_3y"] = 2.0 - 0.2 * i
        r["fund_house"] = f"AMC{i}"
    frame = _frame(rows)
    houses = [
        {
            "fund_house": f"AMC{i}",
            "sub_category": f"Cat{i}",
            "expense_ratio": 1.0,
            "gross_ir_3y": 0.0,
            "excess_3y": 0.02 if i % 2 == 0 else -0.01,
        }
        for i in range(6)
        for _ in range(3)
    ]
    frame = pl.concat([frame, _frame(houses)], how="diagonal_relaxed")
    out = fund_scorecard(frame)
    row = out.row(0, named=True)
    assert row["reliability_pct"] == pytest.approx(100.0)
    assert row["parent_pct"] is not None
    expected = (0.3 * row["price_pct"] + 0.4 * row["process_pct"] + 0.2 * 100.0 + 0.1 * row["parent_pct"]) / 1.0
    assert row["score"] == pytest.approx(expected)


def test_fund_scorecard_flags():
    rows = _scorecard_rows(10)
    for r in rows:
        r["sub_category"] = "Small Cap Fund"
    rows[0]["style_r2_3y"] = 0.99
    rows[0]["style_alpha_3y"] = -0.01
    rows[1]["style_r2_3y"] = 0.99
    rows[1]["style_alpha_3y"] = 0.02
    rows[2]["benchmark_basis"] = "price"
    out = fund_scorecard(_frame(rows))
    assert out["flag_closet_indexer"].to_list()[:2] == [True, False]
    assert out["flag_price_basis"].to_list()[:4] == [False, False, True, False]
    assert out["flag_size"].to_list() == [False] * 9 + [True]
    assert out["flag_size"].null_count() == 0
    large = fund_scorecard(_frame(_scorecard_rows()))
    assert not any(large["flag_size"].to_list())


def test_amc_success_rates():
    rows = (
        [{"fund_house": "A", "excess_3y": 0.02}] * 2
        + [{"fund_house": "A", "excess_3y": -0.02}]
        + [{"fund_house": "B", "excess_3y": 0.02}] * 2
        + [{"fund_house": "C", "excess_3y": 0.02, "benchmark_symbol": None}] * 3
        + [{"fund_house": "D", "excess_3y": 0.02, "category": "Index"}] * 3
        + [{"fund_house": "E", "excess_3y": 0.02, "plan": "Regular"}] * 3
    )
    out = amc_success_rates(_frame(rows)).to_dicts()
    by = {r["fund_house"]: r for r in out}
    assert set(by) == {"A", "B"}
    assert by["A"]["n_funds"] == 3
    assert by["A"]["n_beat"] == 2
    assert by["A"]["success_rate"] == pytest.approx(2 / 3)
    assert by["B"]["success_rate"] is None


def test_category_scoreboard_numbers():
    rows = [
        {"excess_3y": e, "excess_5y": f, "ir_3y": i, "expense_ratio": t}
        for e, f, i, t in [
            (0.04, 0.02, 0.5, 0.5),
            (0.02, 0.01, 0.3, 0.6),
            (0.00, -0.01, 0.1, 0.7),
            (-0.02, None, -0.1, 0.8),
            (-0.04, None, -0.3, 0.9),
        ]
    ]
    rows += [{"excess_3y": 0.01, "sub_category": "Tiny Fund"}] * 2
    rows += [{"excess_3y": 0.01, "plan": "Regular"}] * 4
    out = category_scoreboard(_frame(rows))
    assert out.height == 1
    r = out.row(0, named=True)
    assert r["peer_group"] == "Large Cap Fund"
    assert r["n_funds"] == 5
    assert r["pct_beat_3y"] == pytest.approx(0.4)
    assert r["n_5y"] == 3
    assert r["pct_beat_5y"] is None
    assert r["median_excess_3y"] == pytest.approx(0.0)
    assert r["iqr_excess_3y"] == pytest.approx(0.04)
    assert r["median_ir_3y"] == pytest.approx(0.1)
    assert r["median_ter"] == pytest.approx(0.7)


def test_luck_vs_skill():
    zero = luck_vs_skill([0.0] * 50 + [None, math.nan])
    assert (zero.n, zero.observed, zero.bh_discoveries) == (50, 0, 0)
    assert zero.expected == pytest.approx(50 * (1 - stats.norm.cdf(1.96)))
    mixed = luck_vs_skill([8.0, 7.0, 6.0] + [0.0] * 97)
    assert mixed.observed == 3
    assert mixed.bh_discoveries == 3
    assert luck_vs_skill([]).n == 0


def test_fee_alpha_fit_exact_line():
    xs = [0.5, 0.8, 1.0, 1.4, 2.0, 2.2]
    df = pl.DataFrame({"expense_ratio": xs, "excess_3y": [(2 - 1.5 * x) / 100 for x in xs]})
    fit = fee_alpha_fit(df)
    assert fit is not None
    assert fit.n == 6
    assert fit.slope == pytest.approx(-1.5)
    assert fit.intercept == pytest.approx(2.0)
    assert fit.r2 == pytest.approx(1.0)


def test_fee_alpha_fit_none_cases():
    short = pl.DataFrame({"expense_ratio": [0.5, 1.0, 1.5, 2.0], "excess_3y": [0.0] * 4})
    assert fee_alpha_fit(short) is None
    flat = pl.DataFrame({"expense_ratio": [1.0] * 6, "excess_3y": [0.01 * i for i in range(6)]})
    assert fee_alpha_fit(flat) is None


def test_quartile_transitions_perfect_persistence():
    values = np.arange(40, dtype=float)
    panel = pd.DataFrame(dict.fromkeys(range(2018, 2024), values), index=[f"f{i}" for i in range(40)])
    result = quartile_transitions(panel)
    assert result is not None
    assert result.n_pairs == 5
    assert result.years == (2018, 2019, 2020, 2021, 2022)
    assert all(result.probs[i][i] == 1.0 for i in range(4))
    assert result.stay_top == 1.0
    assert result.p_value < 1e-10
    assert sum(map(sum, result.counts)) == 5 * 40


def test_quartile_transitions_independent_panel():
    rng = np.random.default_rng(7)
    panel = pd.DataFrame(rng.normal(size=(200, 6)), columns=list(range(2018, 2024)))
    result = quartile_transitions(panel)
    assert result is not None
    assert abs(result.stay_top - 0.25) < 0.1
    assert result.p_value > 0.01
    assert all(sum(row) == pytest.approx(1.0) for row in result.probs)


def test_quartile_transitions_none_when_too_few_funds():
    panel = pd.DataFrame(np.arange(20, dtype=float).reshape(5, 4), columns=[2020, 2021, 2022, 2023])
    assert quartile_transitions(panel, min_funds=8) is None


def _bench_returns(start: str, end: str, seed: int = 3) -> pd.Series:
    idx = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    return pd.Series(rng.normal(0.0004, 0.008, len(idx)), index=idx, name="bench")


def test_calendar_year_excess_full_years_only():
    bench = _bench_returns("2019-07-01", "2023-06-30")
    drag = 0.0002
    nav_returns = bench - drag
    nav = (1 + nav_returns).cumprod()
    nav = pd.concat([pd.Series([1.0], index=[bench.index[0] - pd.Timedelta(days=1)]), nav]).sort_index()
    out = calendar_year_excess(nav, bench)
    assert list(out.index) == [2020, 2021, 2022]
    assert 2019 not in out.index
    assert 2023 not in out.index
    assert (out < 0).all()
    days = len(pd.bdate_range("2021-01-01", "2021-12-31"))
    assert out.loc[2021] == pytest.approx(-drag * days, abs=0.02)


def test_persistence_matrix_wiring(monkeypatch):
    bench = _bench_returns("2017-01-02", "2024-06-28")
    calls: list[str] = []

    def fake_nav(name: str) -> pd.Series:
        calls.append(name)
        if name == "empty":
            return pd.Series(dtype=float)
        k = int(name[1:])
        returns = bench - 0.0001 * k
        nav = (1 + returns).cumprod()
        return pd.concat([pd.Series([1.0], index=[bench.index[0] - pd.Timedelta(days=1)]), nav]).sort_index()

    monkeypatch.setattr(peer, "nav_series", fake_nav)
    monkeypatch.setattr(peer, "benchmark_total_returns", lambda symbol: (bench, "TRI"))
    names = [f"f{i}" for i in range(12)] + ["empty"]
    result = peer.persistence_matrix(names, "NIFTY 50", min_funds=8)
    assert result is not None
    assert "empty" in calls
    assert result.stay_top == 1.0
    assert peer.persistence_matrix(["empty"], "NIFTY 50") is None


def test_family_flows_wiring(monkeypatch):
    seen: dict[str, object] = {}

    def fake_load(codes):
        seen["codes"] = codes
        return "loaded"

    def fake_aggregate(flows, by):
        seen["aggregate"] = (flows, by)
        return "aggregated"

    def fake_summary(flows, by, periods):
        seen["summary"] = (flows, by, periods)
        return pl.DataFrame({"family": ["X"]})

    monkeypatch.setattr(peer, "load_scheme_flows", fake_load)
    monkeypatch.setattr(peer, "aggregate_flows", fake_aggregate)
    monkeypatch.setattr(peer, "trailing_flow_summary", fake_summary)
    out = peer.family_flows([1, 2], periods=3)
    assert out["family"].to_list() == ["X"]
    assert seen["codes"] == [1, 2]
    assert seen["aggregate"] == ("loaded", "family")
    assert seen["summary"] == ("aggregated", "family", 3)


def test_index_funds_are_never_closet_indexers():
    rows = _scorecard_rows(10)
    for r in rows:
        r["category"] = "Index"
        r["sub_category"] = "Index Funds"
        r["style_r2_3y"] = 0.999
        r["style_alpha_3y"] = -0.002
    out = fund_scorecard(_frame(rows))
    assert not any(out["flag_closet_indexer"].to_list())
