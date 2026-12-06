"""Missing metrics reach the database as NULL, so 'has a value' checks never count a NaN."""

from __future__ import annotations

import math

from data.repositories import scheme_metrics


def test_nan_becomes_null_and_real_values_pass_through():
    assert scheme_metrics._null_if_nan(math.nan) is None
    assert scheme_metrics._null_if_nan(0.0) == 0.0
    assert scheme_metrics._null_if_nan(-1.5) == -1.5
    assert scheme_metrics._null_if_nan("TRI") == "TRI"
    assert scheme_metrics._null_if_nan(None) is None
    assert scheme_metrics._null_if_nan({"Large": 0.9}) == {"Large": 0.9}
