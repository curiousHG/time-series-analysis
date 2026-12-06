"""SQLModel ORM models for mutual fund data."""

import datetime

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from core.constants import TABLE_ARGS
from core.enums import SourceStatus


class MfNav(SQLModel, table=True):
    """Daily NAV per scheme, keyed (scheme_code, date). Resolve scheme_name via AmfiScheme join."""

    __tablename__ = "mf_nav"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True, foreign_key="amfi_schemes.scheme_code")
    date: datetime.date = Field(primary_key=True)
    nav: float


class MfHolding(SQLModel, table=True):
    """Per-fund holdings (instrument + weight + ISIN), keyed on scheme_code FK."""

    __tablename__ = "mf_holdings"
    __table_args__ = TABLE_ARGS

    id: int | None = Field(default=None, primary_key=True)
    scheme_code: int = Field(foreign_key="amfi_schemes.scheme_code", index=True)
    portfolio_date: datetime.date | None = None
    instrument_name: str | None = None
    isin: str | None = None
    issuer_name: str | None = None
    asset_class: str | None = None
    asset_sub_class: str | None = None
    asset_type: str | None = None
    weight: float | None = None
    value: float | None = None
    quantity: float | None = None
    industry: str | None = None
    market_cap: str | None = None
    credit_rating: str | None = None
    credit_rating_eq: str | None = None


class MfSectorAllocation(SQLModel, table=True):
    __tablename__ = "mf_sector_allocation"
    __table_args__ = TABLE_ARGS

    id: int | None = Field(default=None, primary_key=True)
    scheme_code: int = Field(foreign_key="amfi_schemes.scheme_code", index=True)
    portfolio_date: datetime.date | None = None
    sector: str | None = None
    weight: float | None = None


class MfAssetAllocation(SQLModel, table=True):
    __tablename__ = "mf_asset_allocation"
    __table_args__ = TABLE_ARGS

    id: int | None = Field(default=None, primary_key=True)
    scheme_code: int = Field(foreign_key="amfi_schemes.scheme_code", index=True)
    portfolio_date: datetime.date | None = None
    asset_class: str | None = None
    weight: float | None = None


class MfRegistry(SQLModel, table=True):
    """Tracked-fund registry, keyed scheme_code. Codeless funds get synthetic negative codes on sync."""

    __tablename__ = "mf_registry"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True, foreign_key="amfi_schemes.scheme_code")
    nav_status: str = Field(default=SourceStatus.PENDING)
    holdings_status: str = Field(default=SourceStatus.PENDING)
    metadata_status: str = Field(default=SourceStatus.PENDING)
    added_at: datetime.datetime = Field(default_factory=datetime.datetime.utcnow)
    last_attempted_at: datetime.datetime | None = None
    advisorkhoj_slug: str | None = None


class MfAmc(SQLModel, table=True):
    """AMC dim table (~50 rows) feeding fund_house_id FKs; normalised out of amfi_schemes."""

    __tablename__ = "mf_amc"
    __table_args__ = TABLE_ARGS

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)


class MfCategory(SQLModel, table=True):
    """Scheme-category dim table (~50 rows) feeding category_id FKs; same dedup story as MfAmc."""

    __tablename__ = "mf_category"
    __table_args__ = TABLE_ARGS

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)


class AmfiScheme(SQLModel, table=True):
    """Canonical scheme dim table; every MF table FKs here on `scheme_code`. Codeless funds get synthetic
    negative scheme_codes."""

    __tablename__ = "amfi_schemes"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True)
    isin_growth: str | None = Field(default=None, index=True)
    isin_reinvestment: str | None = None
    scheme_name: str
    plan: str | None = Field(default=None, index=True)
    option: str | None = Field(default=None, index=True)
    nav: float | None = None
    nav_date: datetime.date | None = None
    fund_house_id: int | None = Field(default=None, foreign_key="mf_amc.id", index=True)
    category_id: int | None = Field(default=None, foreign_key="mf_category.id", index=True)
    sub_category: str | None = Field(default=None, index=True)
    db_added_at: datetime.datetime | None = Field(default=None, index=True)


class MfMetadata(SQLModel, table=True):
    """AdvisorKhoj-sourced metadata, keyed scheme_code."""

    __tablename__ = "mf_metadata"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True, foreign_key="amfi_schemes.scheme_code")
    aum_crores: float | None = None
    aum_as_of: datetime.date | None = None
    expense_ratio: float | None = None
    expense_ratio_as_of: datetime.date | None = None
    fund_manager: str | None = None
    benchmark: str | None = None
    launch_date: datetime.date | None = None
    exit_load: str | None = None
    asset_class: str | None = None
    status: str | None = None
    min_investment: float | None = None
    min_topup: float | None = None
    turnover_ratio: float | None = None
    investment_objective: str | None = None
    risk_level: str | None = None
    source_url: str | None = None
    fetched_at: datetime.datetime | None = None
    fund_house_id: int | None = Field(default=None, foreign_key="mf_amc.id", index=True)
    category_id: int | None = Field(default=None, foreign_key="mf_category.id", index=True)


class MfSchemeMetrics(SQLModel, table=True):
    """Cached output of services.mf.metrics.compute_metrics_for_scheme; stale when `computed_at_nav_date` lags
    MfNav.max(date)."""

    __tablename__ = "mf_scheme_metrics"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True, foreign_key="amfi_schemes.scheme_code")

    cagr_1y: float | None = None
    cagr_3y: float | None = None
    cagr_5y: float | None = None
    cagr_10y: float | None = None

    vol_1y: float | None = None
    downside_vol_1y: float | None = None
    sharpe_1y: float | None = None
    sortino_1y: float | None = None
    calmar_1y: float | None = None
    gain_to_pain_1y: float | None = None

    max_dd_1y: float | None = None
    cumulative_return_1y: float | None = None
    avg_daily_return_1y: float | None = None

    win_rate_1y: float | None = None
    best_day_1y: float | None = None
    worst_day_1y: float | None = None
    var_95_1y: float | None = None
    cvar_95_1y: float | None = None
    skew_1y: float | None = None
    kurt_1y: float | None = None

    kelly_1y: float | None = None
    avg_win_1y: float | None = None
    avg_loss_1y: float | None = None
    payoff_ratio_1y: float | None = None

    max_dd_all: float | None = None
    pct_from_ath: float | None = None

    abs_return_3m: float | None = None
    abs_return_6m: float | None = None
    abs_return_1y: float | None = None

    pct_equity: float | None = None
    pct_debt: float | None = None
    pct_cash: float | None = None

    pct_top3: float | None = None
    pct_top5: float | None = None
    pct_top10: float | None = None

    alpha_1y: float | None = None
    beta_1y: float | None = None
    r2_1y: float | None = None
    tracking_error_1y: float | None = None

    vol_3y: float | None = None
    sharpe_3y: float | None = None
    sortino_3y: float | None = None
    max_dd_3y: float | None = None
    psr_3y: float | None = None
    excess_3y: float | None = None
    excess_5y: float | None = None
    alpha_3y: float | None = None
    beta_3y: float | None = None
    te_3y: float | None = None
    ir_3y: float | None = None
    ir_5y: float | None = None
    gross_ir_3y: float | None = None
    te_5y: float | None = None
    gross_ir_5y: float | None = None
    up_capture_3y: float | None = None
    down_capture_3y: float | None = None
    beat_rate_1y_windows: float | None = None
    style_alpha_3y: float | None = None
    style_alpha_t_3y: float | None = None
    style_r2_3y: float | None = None
    style_weights_3y: dict | None = Field(default=None, sa_column=Column(JSONB(none_as_null=True), nullable=True))
    benchmark_symbol: str | None = None
    benchmark_basis: str | None = None

    inception_date: datetime.date | None = None

    rolling_1y_min: float | None = None
    rolling_1y_median: float | None = None
    rolling_1y_mean: float | None = None
    rolling_1y_max: float | None = None
    rolling_3y_min: float | None = None
    rolling_3y_median: float | None = None
    rolling_3y_mean: float | None = None
    rolling_3y_max: float | None = None
    rolling_5y_min: float | None = None
    rolling_5y_median: float | None = None
    rolling_5y_mean: float | None = None
    rolling_5y_max: float | None = None

    last_nav: float | None = None
    last_nav_date: datetime.date | None = None
    history_days: int | None = None

    computed_at: datetime.datetime | None = None
    computed_at_nav_date: datetime.date | None = None


class MfTradebook(SQLModel, table=True):
    """Kite/Zerodha trade rows. `scheme_code` denormalised on import via ISIN→amfi_schemes;
    ISIN stays the broker's source-of-truth.
    """

    __tablename__ = "mf_tradebook"
    __table_args__ = TABLE_ARGS

    trade_id: str = Field(primary_key=True)
    symbol: str
    isin: str
    trade_date: datetime.date
    scheme_code: int | None = Field(default=None, foreign_key="amfi_schemes.scheme_code", index=True)
    exchange: str | None = None
    segment: str | None = None
    series: str | None = None
    trade_type: str
    auction: str | None = None
    quantity: float
    price: float
    order_id: str | None = None
    order_execution_time: str | None = None


class MfAaum(SQLModel, table=True):
    """AMFI average AUM per scheme plan per disclosure period (quarterly; monthly before FY2007-08), in ₹ lakhs.

    No FK to amfi_schemes: AMFI history includes merged and wound-up schemes absent from today's master.
    """

    __tablename__ = "mf_aaum"
    __table_args__ = TABLE_ARGS

    scheme_code: int = Field(primary_key=True)
    period_end: datetime.date = Field(primary_key=True, index=True)
    scheme_name: str | None = None
    aaum_lakhs: float
    fof_domestic_lakhs: float = 0.0
    category: str | None = None
    fund_house: str | None = None
