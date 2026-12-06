"""The Methodology page content stays well-formed and in step with the metrics schema."""

from __future__ import annotations

import re

import pytest

from core.models import MfSchemeMetrics
from ui.views.methodology.content import (
    INDEX,
    PIPELINE,
    TABS,
    Callout,
    Diagram,
    Eq,
    Md,
    Status,
)

_METRIC_COLUMNS = {c.name for c in MfSchemeMetrics.__table__.columns}
_DIAGRAMS = [PIPELINE] + [b.code for t in TABS for s in t.sections for b in s.blocks if isinstance(b, Diagram)]
_TEXTS = [b.text for t in TABS for s in t.sections for b in s.blocks if isinstance(b, Md | Callout)]


def test_every_section_has_content_and_tabs_are_unique():
    titles = [t.title for t in TABS]
    assert len(titles) == len(set(titles))
    for tab in TABS:
        assert tab.sections
        for section in tab.sections:
            assert section.blocks, section.title


def test_index_rows_point_at_real_tabs():
    titles = {t.title for t in TABS}
    for row in INDEX:
        assert row.tab in titles, row


@pytest.mark.parametrize("row", [r for r in INDEX if r.where in {"metrics cache", "Screener", "Screener, Risk map"}])
def test_index_metric_columns_exist(row):
    for token in (t.strip() for t in row.columns.split(",")):
        if token.endswith("*"):
            assert any(c.startswith(token[:-1]) for c in _METRIC_COLUMNS), token
        else:
            assert token in _METRIC_COLUMNS, token


def test_inline_math_delimiters_are_balanced():
    for text in _TEXTS:
        assert text.count("$") % 2 == 0, text[:80]


def test_display_equations_have_balanced_braces():
    for tab in TABS:
        for section in tab.sections:
            for block in section.blocks:
                if isinstance(block, Eq):
                    tex = re.sub(r"\\[{}]", "", block.latex)
                    assert tex.count("{") == tex.count("}"), block.latex
                    assert tex.count(r"\left") == tex.count(r"\right"), block.latex


@pytest.mark.parametrize("code", _DIAGRAMS)
def test_mermaid_diagrams_are_well_formed(code):
    assert code.startswith(("flowchart LR", "flowchart TD"))
    assert code.count('"') % 2 == 0
    for opener, closer in ("[]", "()", "{}"):
        assert code.count(opener) == code.count(closer), opener
    assert code.count("subgraph") == len(re.findall(r"^\s*end\s*$", code, flags=re.MULTILINE))


def test_planned_rows_never_claim_live_columns():
    for row in INDEX:
        if row.status == Status.PLANNED and row.columns != "planned":
            assert row.columns not in _METRIC_COLUMNS, row
