"""Data-package constants: external URLs/headers, fetch thresholds, schema field maps."""

from __future__ import annotations

import polars as pl

from core.models import MfSchemeMetrics

MFAPI_BASE_URL = "https://api.mfapi.in/mf"
AMFI_NAV_ALL_URL = "https://www.amfiindia.com/spages/NAVAll.txt"
BASE_OVERVIEW_URL = "https://www.advisorkhoj.com/mutual-funds-research/{scheme_name}"
NAV_URL = "https://www.advisorkhoj.com/mutual-funds-research/getCompleteNavReportForFundOverview"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "text/html",
}

NSE_EQUITY_LIST_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
NIFTY500_LIST_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
NSE_HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "text/csv,*/*"}

AMFI_AAUM_SCHEMEWISE_URL = "https://www.amfiindia.com/api/average-aum-schemewise"
AMFI_AAUM_FLOOR_YEAR = 2016
AMFI_REQUEST_INTERVAL_S = 1.0

NIFTYINDICES_BASE_URL = "https://www.niftyindices.com"
NIFTYINDICES_TRI_PATH = "/BackPage/getTotalReturnIndexString"
NIFTYINDICES_HISTORY_PAGE = "https://www.niftyindices.com/reports/historical-data"
NIFTYINDICES_EARLIEST = "01-Jan-1990"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
NIFTYINDICES_HEADERS = {
    "User-Agent": BROWSER_USER_AGENT,
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Content-Type": "application/json; charset=UTF-8",
    "X-Requested-With": "XMLHttpRequest",
    "Origin": NIFTYINDICES_BASE_URL,
    "Referer": NIFTYINDICES_HISTORY_PAGE,
}

MIN_FETCH_DAYS = 5
EMPTY_OHLCV = pl.DataFrame(
    schema={
        "Date": pl.Date,
        "Open": pl.Float64,
        "High": pl.Float64,
        "Low": pl.Float64,
        "Close": pl.Float64,
        "Volume": pl.Int64,
    }
)

HOLDINGS_FIELD_MAP = {
    "portfolioDate": "portfolio_date",
    "instrumentName": "instrument_name",
    "isin": "isin",
    "issuerName": "issuer_name",
    "assetClass": "asset_class",
    "assetSubClass": "asset_sub_class",
    "assetType": "asset_type",
    "weight": "weight",
    "value": "value",
    "quantity": "quantity",
    "industry": "industry",
    "marketCapBucket": "market_cap",
    "creditRating": "credit_rating",
    "creditRatingEq": "credit_rating_eq",
}

METRIC_FIELDS: tuple[str, ...] = (
    "cagr_1y", "cagr_3y", "cagr_5y", "cagr_10y",
    "vol_1y", "downside_vol_1y", "sharpe_1y", "sortino_1y", "calmar_1y", "gain_to_pain_1y",
    "max_dd_1y", "cumulative_return_1y", "avg_daily_return_1y",
    "win_rate_1y", "best_day_1y", "worst_day_1y", "var_95_1y", "cvar_95_1y", "skew_1y", "kurt_1y",
    "kelly_1y", "avg_win_1y", "avg_loss_1y", "payoff_ratio_1y",
    "max_dd_all", "pct_from_ath",
    "abs_return_3m", "abs_return_6m", "abs_return_1y",
    "pct_equity", "pct_debt", "pct_cash",
    "pct_top3", "pct_top5", "pct_top10",
    "alpha_1y", "beta_1y", "r2_1y", "tracking_error_1y",
    "vol_3y", "sharpe_3y", "sortino_3y", "max_dd_3y", "psr_3y",
    "excess_3y", "excess_5y", "alpha_3y", "beta_3y", "te_3y", "ir_3y", "ir_5y", "gross_ir_3y",
    "te_5y", "gross_ir_5y",
    "up_capture_3y", "down_capture_3y", "beat_rate_1y_windows",
    "style_alpha_3y", "style_alpha_t_3y", "style_r2_3y", "style_weights_3y",
    "benchmark_symbol", "benchmark_basis",
    "rolling_1y_min", "rolling_1y_median", "rolling_1y_mean", "rolling_1y_max",
    "rolling_3y_min", "rolling_3y_median", "rolling_3y_mean", "rolling_3y_max",
    "rolling_5y_min", "rolling_5y_median", "rolling_5y_mean", "rolling_5y_max",
    "inception_date", "last_nav", "last_nav_date", "history_days",
)  # fmt: skip

STRUCTURED_METRIC_FIELDS: tuple[str, ...] = ("style_weights_3y",)

METRIC_COLS = [
    c for c in MfSchemeMetrics.__table__.columns if c.name != "scheme_code" and c.name not in STRUCTURED_METRIC_FIELDS
]
