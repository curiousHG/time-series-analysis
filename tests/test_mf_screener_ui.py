"""Consistency checks for the MF Screener metric catalog and the held-funds helper."""

from __future__ import annotations

import pytest

from core.models import MfSchemeMetrics
from mutual_funds import metric_catalog as catalog
from ui.views.mf_screener import holdings

SCORECARD_COLUMNS = {
    "score",
    "price_pct",
    "process_pct",
    "reliability_pct",
    "parent_pct",
    "peer_group",
    "flag_closet_indexer",
    "flag_size",
    "flag_price_basis",
    "family_aum_cr",
    "flow_pct_1y",
    "aum_growth_1y",
    "turnover_ratio",
    "risk_level",
    "exit_load",
    "scheme_name",
    "fund_house",
    "category",
    "sub_category",
    "plan",
    "option",
    "aum_crores",
    "expense_ratio",
    "benchmark",
    "inception_date",
}


def test_every_grouped_label_has_a_column_type():
    typed = catalog.METRIC_NUMERIC_COLS | catalog.METRIC_TEXT_COLS
    missing = [label for labels in catalog.METRIC_GROUPS.values() for label in labels if label not in typed]
    assert not missing


def test_percent_columns_are_numeric():
    assert set(catalog.METRIC_PCT_COLS) <= catalog.METRIC_NUMERIC_COLS


def test_evidence_preset_is_selectable():
    assert set(catalog.EVIDENCE_PRESET) <= set(catalog.ALL_METRIC_COLS)


def test_rename_keys_exist_in_metrics_model_or_scorecard():
    known = set(MfSchemeMetrics.model_fields) | SCORECARD_COLUMNS | {"nav_status"}
    unknown = [key for key in catalog.METRIC_RENAME if key not in known]
    assert not unknown


@pytest.mark.parametrize("axes", [catalog.RISK_AXIS_OPTIONS, catalog.RETURN_AXIS_OPTIONS])
def test_axis_defaults_are_three_year(axes):
    assert next(iter(axes)).endswith("3y")


def test_held_scheme_names_without_tradebook(monkeypatch):
    monkeypatch.setattr(holdings, "load_txn_data", lambda: None)
    assert holdings.held_scheme_names() == []
