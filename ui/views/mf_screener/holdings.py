"""Funds currently held in the tradebook portfolio, shared by the screener tabs."""

from __future__ import annotations

from services.portfolio.analytics import fund_values_from_nav
from services.portfolio.value import get_mapped_data
from ui.state.loaders import load_txn_data

__all__ = ["held_scheme_names"]


def held_scheme_names() -> list[str]:
    """Sorted scheme names with a non-zero position; empty without a tradebook."""
    txn = load_txn_data()
    result = get_mapped_data(txn) if txn is not None else None
    if result is None:
        return []
    mapped, portfolio_nav = result
    return sorted(fund_values_from_nav(mapped, portfolio_nav))
