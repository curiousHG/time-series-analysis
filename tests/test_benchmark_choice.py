"""benchmark_for_fund gives equity funds an equity index and everything else none."""

from __future__ import annotations

import polars as pl
import pytest

from services import benchmarks
from services.mf import screener


@pytest.mark.parametrize(
    ("sub_category", "metadata", "expected"),
    [
        ("Arbitrage Fund", "Nifty 50 Arbitrage TRI", None),
        ("FoF Domestic", "Domestic Price of Gold", None),
        ("Silver ETF", "Domestic Price of Silver", None),
        ("Fund of Funds investing overseas", "MSCI Emerging Markets Index", None),
        ("FoF Domestic", "CRISIL Hybrid 50+50 Moderate Index", None),
        ("Index Funds", None, None),
        ("Equity Funds", None, None),
        ("Liquid Fund", "Nifty 50 TRI", None),
        ("Index Funds", "Nifty Next 50 TRI", "Nifty Next 50"),
        ("Index Funds", "Nifty 50 TRI", "^NSEI"),
        ("FoF Overseas", "Nasdaq 100 TRI", "^NDX"),
        ("Flexi Cap Fund", None, "Nifty 500"),
        ("Large Cap Fund", "Nifty 100 TRI", "Nifty 100"),
        ("Aggressive Hybrid Fund", "CRISIL Hybrid 35+65 - Aggressive Index", "Nifty 500"),
        ("Dividend Yield Fund", None, "Nifty 500"),
        ("Some New Equity Category", None, "^NSEI"),
    ],
)
def test_benchmark_for_fund(sub_category, metadata, expected):
    assert benchmarks.benchmark_for_fund(sub_category, metadata) == expected


def test_plan_falls_back_to_the_advisorkhoj_slug(monkeypatch):
    view = pl.DataFrame(
        {
            "scheme_name": [
                "Motilal Oswal Midcap Fund - Growth (127042)",
                "Motilal Oswal Midcap Fund - Growth (127039)",
            ],
            "amfi_plan": [None, None],
            "amfi_option": ["Growth", "Growth"],
            "advisorkhoj_slug": [
                "Motilal Oswal Midcap Fund-Direct Plan-Growth Option",
                "motilal-oswal-midcap-fund-regular-plan-growth-option",
            ],
        },
        schema={"scheme_name": pl.Utf8, "amfi_plan": pl.Utf8, "amfi_option": pl.Utf8, "advisorkhoj_slug": pl.Utf8},
    )
    monkeypatch.setattr(screener, "load_screener_view", lambda: view)
    assert screener.build_screener_df()["plan"].to_list() == ["Direct", "Regular"]
