"""The Methodology page content stays well-formed, self-explaining, and in step with the metrics schema."""

from __future__ import annotations

import re

import pytest

from core.models import MfSchemeMetrics
from services.mf import compare, evidence_math, peer, portfolio_builder
from ui.views.methodology.content import (
    ABBREVIATIONS,
    INDEX,
    LEARNING_PATH,
    PIPELINE,
    SYMBOLS,
    TABS,
    Callout,
    Diagram,
    Eq,
    Example,
    Md,
    Status,
    Where,
)

_METRIC_COLUMNS = {c.name for c in MfSchemeMetrics.__table__.columns}
_SECTIONS = [s for t in TABS for s in t.sections]
_BLOCKS = [b for s in _SECTIONS for b in s.blocks]
_DIAGRAMS = [LEARNING_PATH, PIPELINE] + [b.code for b in _BLOCKS if isinstance(b, Diagram)]
_EQUATIONS = [b.latex for b in _BLOCKS if isinstance(b, Eq)]
_WHERE_TERMS = [term for b in _BLOCKS if isinstance(b, Where) for term in b.terms]


def _prose() -> list[str]:
    texts = [t.intro for t in TABS] + [s.title for s in _SECTIONS]
    texts += [b.text for b in _BLOCKS if isinstance(b, Md | Callout | Example)]
    texts += [meaning for _, meaning in _WHERE_TERMS]
    texts += [a.meaning for a in ABBREVIATIONS] + [s.meaning for s in SYMBOLS]
    return texts


def test_tabs_build_up_in_numbered_order():
    assert [t.title.split(" · ")[0] for t in TABS] == [str(i) for i in range(1, len(TABS) + 1)]
    for tab in TABS:
        assert tab.sections
        for section in tab.sections:
            assert section.blocks, section.title


def test_every_section_with_an_equation_explains_its_symbols():
    for section in _SECTIONS:
        if any(isinstance(b, Eq) for b in section.blocks):
            assert any(isinstance(b, Where) for b in section.blocks), section.title


def test_every_abbreviation_in_the_prose_is_in_the_glossary():
    known = {a.short for a in ABBREVIATIONS}
    used = set()
    for text in _prose():
        plain = re.sub(r"`[^`]*`|\$[^$]*\$", " ", text)
        used.update(re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", plain))
    assert used <= known, sorted(used - known)


def test_glossary_entries_are_unique_and_spelled_out():
    shorts = [a.short for a in ABBREVIATIONS]
    assert len(shorts) == len(set(shorts))
    for a in ABBREVIATIONS:
        assert len(a.full.split()) >= 2, a.short
        assert a.meaning, a.short
    for s in SYMBOLS:
        assert s.name and s.meaning, s.latex


def test_index_rows_point_at_real_tabs():
    titles = {t.title for t in TABS}
    for row in INDEX:
        assert row.tab in titles, row


_FLOW_COLUMNS = {"flow_cr", "flow_pct"}


@pytest.mark.parametrize("row", [r for r in INDEX if r.status != Status.PLANNED])
def test_index_names_real_columns_or_functions(row):
    for token in (t.strip() for t in row.columns.split(",")):
        if token.endswith("*"):
            assert any(c.startswith(token[:-1]) for c in _METRIC_COLUMNS), token
        else:
            assert (
                token in _METRIC_COLUMNS
                or token in _FLOW_COLUMNS
                or any(hasattr(module, token) for module in (peer, evidence_math, compare, portfolio_builder))
            ), token


def test_inline_math_delimiters_are_balanced():
    for text in _prose():
        assert text.count("$") % 2 == 0, text[:80]


@pytest.mark.parametrize("tex", _EQUATIONS + [sym for sym, _ in _WHERE_TERMS] + [s.latex for s in SYMBOLS])
def test_latex_braces_and_delimiters_balance(tex):
    stripped = re.sub(r"\\[{}]", "", tex)
    assert stripped.count("{") == stripped.count("}"), tex
    assert tex.count(r"\left") == tex.count(r"\right"), tex
    assert "$" not in tex, tex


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
