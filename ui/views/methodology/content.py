"""Methodology page content as data: an index of what is implemented, and the maths and reasoning behind it.

Prose is markdown with inline `$...$` KaTeX; display equations are bare LaTeX for `st.latex`; diagrams are mermaid.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    LIVE = "Live"
    COMPUTED = "Computed, UI pending"
    PLANNED = "Planned"


class CalloutKind(StrEnum):
    INFO = "info"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Md:
    text: str


@dataclass(frozen=True, slots=True)
class Eq:
    latex: str
    note: str = ""


@dataclass(frozen=True, slots=True)
class Diagram:
    code: str
    height: int


@dataclass(frozen=True, slots=True)
class Callout:
    text: str
    kind: CalloutKind = CalloutKind.INFO


Block = Md | Eq | Diagram | Callout


@dataclass(frozen=True, slots=True)
class Section:
    title: str
    status: Status
    blocks: tuple[Block, ...]


@dataclass(frozen=True, slots=True)
class Tab:
    title: str
    intro: str
    sections: tuple[Section, ...]


@dataclass(frozen=True, slots=True)
class IndexRow:
    area: str
    measure: str
    columns: str
    data: str
    where: str
    status: Status
    tab: str


@dataclass(frozen=True, slots=True)
class Reference:
    finding: str
    consequence: str
    source: str
    url: str


PIPELINE = """flowchart LR
  subgraph SRC["External sources"]
    direction TB
    NAVSRC["MFAPI / AdvisorKhoj<br/>daily NAV"]
    NI["niftyindices<br/>total-return indices"]
    AA["AMFI<br/>quarterly average AUM"]
    AK["AdvisorKhoj<br/>TER, holdings, benchmark"]
  end
  subgraph DB["PostgreSQL"]
    direction TB
    NAV[("mf_nav")]
    TRI[("index_tri")]
    AUM[("mf_aaum")]
    META[("mf_metadata")]
  end
  subgraph CALC["services/mf"]
    direction TB
    RET["Returns<br/>daily, weekly, monthly"]
    REL["Benchmark-relative<br/>excess, TE, IR, capture"]
    RISK["Risk-adjusted<br/>Sharpe, Sortino, PSR"]
    STY["Style analysis<br/>7 factor TRIs + cash"]
    FLOW["Flows<br/>AUM net of NAV growth"]
  end
  MET[("mf_scheme_metrics")]
  PEER["Peer ranks and scorecard<br/>planned"]
  UI["MF Screener tabs<br/>planned"]
  NAVSRC --> NAV
  NI --> TRI
  AA --> AUM
  AK --> META
  NAV --> RET
  TRI --> REL
  TRI --> STY
  META --> REL
  RET --> REL
  RET --> RISK
  RET --> STY
  AUM --> FLOW
  REL --> MET
  RISK --> MET
  STY --> MET
  MET --> PEER
  FLOW --> PEER
  PEER --> UI
  classDef planned stroke-dasharray: 5 4,stroke:#94a3b8,color:#cbd5e1
  class PEER,UI planned
"""

TRI_VS_PRICE = """flowchart LR
  P["Price index<br/>P(t)"] -->|"+ dividends D(t) reinvested"| T["Total-return index<br/>TRI(t)"]
  F["Fund NAV<br/>dividends already inside"] --> C{"Compare fund<br/>against"}
  C -->|"price index"| B1["Benchmark misses the dividend yield d<br/>alpha overstated by about beta x d"]
  C -->|"TRI"| B2["Like for like<br/>alpha is the true value added"]
"""

DECOMPOSITION = """flowchart LR
  R["Fund weekly return<br/>net of TER"] --> S["Style return<br/>sum of w_k x factor TRI<br/>buyable with index funds"]
  R --> A["Selection alpha<br/>mean of the residual<br/>what the manager added"]
  R --> N["Residual noise<br/>tracking error of selection"]
  S --> Q1["Large, Mid, Small,<br/>Value, Momentum,<br/>Quality, LowVol, Cash"]
  A --> Q2["t-stat: is it more<br/>than luck?"]
  N --> Q3["R squared: how much<br/>is just style?"]
"""

READING_A_FUND = """flowchart LR
  A["Fund"] --> B{"At least 3 years<br/>of NAV?"}
  B -->|"no"| X["Too little evidence<br/>treat 1Y numbers as noise"]
  B -->|"yes"| C{"Benchmark basis<br/>is TRI?"}
  C -->|"no, price"| W["Alpha is overstated<br/>by about the dividend yield"]
  C -->|"yes"| D{"Style R squared above 0.97<br/>and selection alpha at or below 0?"}
  W --> D
  D -->|"yes"| E["Closet indexer<br/>a cheaper index fund does the same job"]
  D -->|"no"| F{"Selection alpha t-stat<br/>above 2?"}
  F -->|"no"| G["Alpha not distinguishable from luck<br/>let fees and style decide"]
  F -->|"yes"| H["Evidence of skill<br/>check fees, size and flows next"]
"""

SCORECARD = """flowchart LR
  P1["Price 30%<br/>1 minus TER rank"] --> S
  P2["Process 40%<br/>gross IR rank"] --> S
  P3["Reliability 20%<br/>alpha t, beat rate,<br/>down capture"] --> S
  P4["Parent 10%<br/>AMC success rate"] --> S
  S(("Score<br/>0 to 100"))
  classDef planned stroke-dasharray: 5 4,stroke:#94a3b8,color:#cbd5e1
  class P1,P2,P3,P4,S planned
"""

_RETURNS = Tab(
    title="Returns & benchmarks",
    intro=(
        "Everything starts from the daily NAV. Comparisons are made against **total-return** indices, "
        "because a fund's NAV already contains the dividends of the stocks it holds."
    ),
    sections=(
        Section(
            title="From NAV to period returns",
            status=Status.LIVE,
            blocks=(
                Md("The simple daily return of a fund on trading day $t$:"),
                Eq(r"r_t = \frac{\mathrm{NAV}_t}{\mathrm{NAV}_{t-1}} - 1"),
                Md(
                    "Daily returns are compounded into weekly (week ending Friday) or month-end returns. "
                    "Benchmark-relative statistics use **weekly** returns: Indian NAVs are struck at the close, "
                    "but a fund's foreign holdings, debt marks and illiquid small caps can lag the index by a day. "
                    "Compounding to weeks removes most of that asynchronous-pricing noise while keeping about "
                    "156 observations in three years."
                ),
                Eq(r"R_w = \prod_{t \in w} \left(1 + r_t\right) - 1"),
                Md(
                    "Annualised (geometric) return over $n$ periods, with $m$ periods per year "
                    "($m = 252$ daily, $52$ weekly, $12$ monthly):"
                ),
                Eq(r"\mathrm{CAGR} = \left( \prod_{i=1}^{n} \left(1 + R_i\right) \right)^{m/n} - 1"),
            ),
        ),
        Section(
            title="Why total-return indices (TRI)",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "A price index $P_t$ ignores dividends; the total-return index reinvests them. "
                    "With dividend $D_t$ paid on day $t$:"
                ),
                Eq(r"\mathrm{TRI}_t = \mathrm{TRI}_{t-1} \cdot \frac{P_t + D_t}{P_{t-1}}"),
                Md(
                    "A fund's NAV grows with the dividends its holdings pay, so comparing it to a price index "
                    "hands the fund a free head start equal to the dividend yield $d$. Because "
                    r"$R_b^{\mathrm{TRI}} \approx R_b^{\mathrm{price}} + d$ and $\alpha = R_f - \beta R_b$:"
                ),
                Eq(
                    r"\alpha^{\mathrm{price}} - \alpha^{\mathrm{TRI}} \approx \beta \, d \approx 1\text{ to }1.5\% \text{ a year for Indian equity}"
                ),
                Diagram(TRI_VS_PRICE, height=250),
                Md(
                    "`benchmark_total_returns` loads the benchmark's TRI from `index_tri` (fetching only the "
                    "missing tail, DB-first). When an index has no TRI series, for example BSE or foreign "
                    "indices, it falls back to the price index and records `benchmark_basis = price`, so you "
                    "can see which funds still carry the bias."
                ),
            ),
        ),
        Section(
            title="Excess return, tracking error and information ratio",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "On aligned weekly returns of the fund $R_{f,i}$ and its category benchmark $R_{b,i}$ "
                    "over the trailing 3 or 5 years ($m = 52$):"
                ),
                Eq(r"\mathrm{ER} = \mathrm{CAGR}_f - \mathrm{CAGR}_b"),
                Eq(r"\mathrm{TE} = \sqrt{m} \; \sigma\!\left(R_{f,i} - R_{b,i}\right)"),
                Eq(
                    r"\mathrm{IR} = \frac{\mathrm{ER}}{\mathrm{TE}}, \qquad "
                    r"\mathrm{IR}_{\mathrm{gross}} = \frac{\mathrm{ER} + \mathrm{TER}}{\mathrm{TE}}"
                ),
                Md(
                    "The information ratio is excess return per unit of active risk. The **gross** IR adds the "
                    "expense ratio back, separating the manager's process from the price you pay for it. "
                    "Morningstar scores its Process pillar on gross IR and prices fees separately, and the "
                    "planned scorecard does the same so fees are not counted twice."
                ),
            ),
        ),
        Section(
            title="CAPM alpha, beta and R squared",
            status=Status.LIVE,
            blocks=(
                Md("A one-factor regression of daily fund returns on daily benchmark returns:"),
                Eq(r"r_{f,t} = a + \beta \, r_{b,t} + \varepsilon_t"),
                Eq(
                    r"\beta = \frac{\operatorname{Cov}\!\left(r_f, r_b\right)}{\operatorname{Var}\!\left(r_b\right)}, "
                    r"\qquad \alpha = 252 \left( \bar r_f - \beta \, \bar r_b \right), "
                    r"\qquad R^2 = \operatorname{Corr}\!\left(r_f, r_b\right)^2"
                ),
                Callout(
                    "This alpha is measured on raw returns. Jensen's alpha on excess returns differs by "
                    r"$(1 - \beta)\, r_f$, which is small for $\beta$ near 1 but about 1.2 points for a "
                    r"$\beta = 0.8$ fund at $r_f = 6\%$. Prefer the style-analysis alpha below for skill.",
                    CalloutKind.WARNING,
                ),
                Md(
                    "`alpha_1y`, `beta_1y`, `r2_1y` and `tracking_error_1y` are live; once metrics are "
                    "recomputed they switch from price-index to TRI benchmarks. `alpha_3y` and `beta_3y` use "
                    "the same formulas over 756 trading days."
                ),
            ),
        ),
        Section(
            title="Up and down capture",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "Morningstar's geometric definition on monthly returns over three years. Let "
                    r"$U = \{ i : R_{b,i} > 0 \}$ be the benchmark's up months and $D$ its down months:"
                ),
                Eq(
                    r"\mathrm{UC} = \frac{\left( \prod_{i \in U} \left(1 + R_{f,i}\right) \right)^{1/|U|} - 1}"
                    r"{\left( \prod_{i \in U} \left(1 + R_{b,i}\right) \right)^{1/|U|} - 1}"
                ),
                Md(
                    "$\\mathrm{DC}$ is the same over $D$. A fund with $\\mathrm{UC} = 0.95$ and "
                    "$\\mathrm{DC} = 0.80$ kept 95% of the rallies but took only 80% of the falls. "
                    "The evidence that capture ratios predict future returns is weak and overlaps with beta, "
                    "so they are shown as descriptive measures and weigh little in the score."
                ),
            ),
        ),
        Section(
            title="Rolling beat rate",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "Over every rolling one-year window $t$ in the fund's history, did the fund beat its "
                    "benchmark TRI $B$?"
                ),
                Eq(
                    r"\mathrm{BR} = \frac{1}{|T|} \sum_{t \in T} "
                    r"\mathbf{1}\!\left[ \frac{\mathrm{NAV}_t}{\mathrm{NAV}_{t-252}} > \frac{B_t}{B_{t-252}} \right]"
                ),
                Md(
                    "A consistency measure: 0.5 is a coin flip. It is descriptive, since consecutive windows "
                    "overlap heavily and are far from independent."
                ),
            ),
        ),
    ),
)

_RISK = Tab(
    title="Risk-adjusted",
    intro="Return per unit of risk, and how confident we can be that a Sharpe ratio is above zero at all.",
    sections=(
        Section(
            title="Sharpe and Sortino",
            status=Status.LIVE,
            blocks=(
                Md("With an annual risk-free rate $r_f$ (6% for funds) converted to a daily rate geometrically:"),
                Eq(r"r_f^{d} = \left(1 + r_f\right)^{1/252} - 1"),
                Eq(r"\mathrm{SR} = \sqrt{252} \; \frac{\overline{r_t - r_f^{d}}}{\sigma\!\left(r_t\right)}"),
                Eq(
                    r"\mathrm{Sortino} = \sqrt{252} \; \frac{\overline{r_t - r_f^{d}}}"
                    r"{\sqrt{\frac{1}{n} \sum_{t} \min\!\left(r_t - r_f^{d}, \, 0\right)^2}}"
                ),
                Callout(
                    "Fixed on 2026-12-06: every Sharpe and Sortino in the app passed an already-daily rate "
                    "to quantstats, which de-annualised it a second time. The effective risk-free rate was "
                    "about 0.02% a year instead of 6%, inflating Sharpe by roughly "
                    r"$r_f / \sigma$, about 0.4 for a fund with 15% volatility.",
                    CalloutKind.WARNING,
                ),
                Md(
                    "`sharpe_1y`, `sortino_1y` are live; `sharpe_3y`, `sortino_3y`, `vol_3y`, `max_dd_3y` use 756 days."
                ),
            ),
        ),
        Section(
            title="Probabilistic Sharpe ratio (PSR)",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "A Sharpe ratio is an estimate. Bailey and López de Prado give the probability that the "
                    r"true Sharpe exceeds a threshold $\mathrm{SR}^*$, correcting for sample length $n$, "
                    r"skewness $\hat\gamma_3$ and (non-excess) kurtosis $\hat\gamma_4$ of the returns:"
                ),
                Eq(
                    r"\widehat{\mathrm{PSR}}\left(\mathrm{SR}^*\right) = \Phi\!\left( "
                    r"\frac{\left(\widehat{\mathrm{SR}} - \mathrm{SR}^*\right)\sqrt{n - 1}}"
                    r"{\sqrt{1 - \hat\gamma_3 \, \widehat{\mathrm{SR}} + \frac{\hat\gamma_4 - 1}{4} \, \widehat{\mathrm{SR}}^2}} "
                    r"\right)"
                ),
                Md(
                    "`psr_3y` uses weekly returns in excess of the weekly risk-free rate, with "
                    r"$\mathrm{SR}^* = 0$ and $\widehat{\mathrm{SR}}$ left per-week (not annualised). "
                    "Negative skew and fat tails, typical of small caps and credit funds, lower the PSR "
                    "for the same headline Sharpe."
                ),
            ),
        ),
        Section(
            title="Deflated Sharpe: the best of many funds",
            status=Status.PLANNED,
            blocks=(
                Md(
                    "Picking the top Sharpe out of $N$ funds selects for luck. Under the null of no skill, "
                    r"the expected maximum Sharpe across $N$ independent trials with Sharpe variance $V$ is "
                    r"($\gamma \approx 0.5772$, the Euler-Mascheroni constant):"
                ),
                Eq(
                    r"\mathbb{E}\left[ \max_{k \le N} \widehat{\mathrm{SR}}_k \right] \approx \sqrt{V} "
                    r"\left( \left(1 - \gamma\right) \Phi^{-1}\!\left(1 - \frac{1}{N}\right) "
                    r"+ \gamma \, \Phi^{-1}\!\left(1 - \frac{1}{N e}\right) \right)"
                ),
                Md(
                    "Using that value as $\\mathrm{SR}^*$ in the PSR gives the deflated Sharpe ratio. "
                    "`expected_max_sharpe` is implemented; the category view will use it to show how high "
                    "the best fund's Sharpe would be by chance alone."
                ),
            ),
        ),
    ),
)

_STYLE = Tab(
    title="Style & skill",
    intro=(
        "How much of a fund's return could you have bought cheaply with factor index funds, and is what "
        "remains more than luck?"
    ),
    sections=(
        Section(
            title="Returns-based style analysis (Sharpe 1992)",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "Explain the fund's weekly returns $R_f$ with $K$ investable factor indices $F_k$, all "
                    "total-return series already in `index_tri`, plus a cash leg earning the weekly "
                    "risk-free rate. Weights are long-only and sum to one, so they read as an effective "
                    "asset mix:"
                ),
                Eq(
                    r"\min_{w} \; \operatorname{Var}\!\left( R_f - \sum_{k=1}^{K} w_k F_k \right) "
                    r"\quad \text{subject to} \quad w_k \ge 0, \quad \sum_{k=1}^{K} w_k = 1"
                ),
                Md(
                    "| Factor | Index (TRI) |\n|---|---|\n"
                    "| Large | Nifty 50 |\n| Mid | Nifty Midcap 150 |\n| Small | Nifty Smallcap 250 |\n"
                    "| Value | Nifty500 Value 50 |\n| Momentum | Nifty200 Momentum 30 |\n"
                    "| Quality | Nifty200 Quality 30 |\n| LowVol | Nifty100 Low Volatility 30 |\n"
                    "| Cash | 6% a year, weekly |"
                ),
                Md(
                    "Solved by SLSQP over the trailing three years of weekly returns (`style_analysis`, "
                    "stored as `style_weights_3y`). Run only for funds with an equity benchmark."
                ),
                Diagram(DECOMPOSITION, height=250),
            ),
        ),
        Section(
            title="Selection alpha, its t-statistic and R squared",
            status=Status.COMPUTED,
            blocks=(
                Md("With the optimal weights $w^*$, the weekly selection return is what style does not explain:"),
                Eq(r"e_i = R_{f,i} - \sum_{k} w_k^{*} F_{k,i}"),
                Eq(
                    r"\alpha_{\mathrm{sel}} = 52 \, \bar e, \qquad "
                    r"t = \frac{\bar e}{s_e / \sqrt{n}}, \qquad "
                    r"R^2_{\mathrm{style}} = 1 - \frac{\operatorname{Var}(e)}{\operatorname{Var}\!\left(R_f\right)}, \qquad "
                    r"\mathrm{TE}_{\mathrm{sel}} = \sqrt{52} \, s_e"
                ),
                Md(
                    "- **$\\alpha_{\\mathrm{sel}}$** (`style_alpha_3y`) is return the factor mix cannot explain, "
                    "net of fees, since NAVs are net of TER.\n"
                    "- **$t$** (`style_alpha_t_3y`) asks whether it is distinguishable from zero; "
                    "$|t| > 2$ is roughly 95% confidence.\n"
                    "- **$R^2_{\\mathrm{style}}$** (`style_r2_3y`) is the share of variance that is just style. "
                    "Amihud and Goyenko (2013) found that **low $R^2$ combined with high alpha** predicts "
                    "future alpha: a selective manager, not a disguised index."
                ),
            ),
        ),
        Section(
            title="Reading a fund",
            status=Status.COMPUTED,
            blocks=(
                Md("How these numbers combine when judging one fund:"),
                Diagram(READING_A_FUND, height=330),
            ),
        ),
    ),
)

_PEERS = Tab(
    title="Peers & score",
    intro=(
        "Numbers only mean something next to the right peers. These pieces rank funds within their SEBI "
        "sub-category, test whether winners stay winners, and combine the evidence into one transparent score."
    ),
    sections=(
        Section(
            title="Net flows from AUM",
            status=Status.COMPUTED,
            blocks=(
                Md(
                    "AMFI publishes quarterly average AUM $A_q$. Growth that the NAV does not explain is new "
                    "money ($\\overline{\\mathrm{NAV}}_q$ is the quarter's average NAV):"
                ),
                Eq(
                    r"F_q = A_q - A_{q-1} \cdot \frac{\overline{\mathrm{NAV}}_q}{\overline{\mathrm{NAV}}_{q-1}}, "
                    r"\qquad \mathrm{flow}\% = \frac{F_q}{A_{q-1}}"
                ),
                Md(
                    "Built in `services/mf/flows.py`. Large inflows into a small-cap fund matter because size "
                    "erodes returns where liquidity is thin (Chen, Hong, Huang and Kubik 2004), and money "
                    "chasing past winners tends to arrive late (Frazzini and Lamont 2008)."
                ),
            ),
        ),
        Section(
            title="Category percentile ranks",
            status=Status.PLANNED,
            blocks=(
                Md("Within a sub-category $c$ of $N_c$ funds, a measure $x$ becomes a 0 to 100 percentile:"),
                Eq(r"P_j(x) = 100 \cdot \frac{\operatorname{rank}\!\left(x_j\right) - 1}{N_c - 1}"),
                Md("Measures where lower is better (TER, down capture) are ranked on $-x$."),
            ),
        ),
        Section(
            title="Does performance persist? A quartile transition test",
            status=Status.PLANNED,
            blocks=(
                Md(
                    "Rank funds into quartiles by calendar-year excess return over the TRI in year $y$, then "
                    "again in $y + 1$, pooling all years. With $n_{ij}$ funds moving from quartile $i$ to $j$:"
                ),
                Eq(
                    r"\hat p_{ij} = \frac{n_{ij}}{\sum_{j} n_{ij}}, \qquad "
                    r"\chi^2 = \sum_{i,j} \frac{\left(n_{ij} - E_{ij}\right)^2}{E_{ij}}, \qquad "
                    r"E_{ij} = \frac{n_{i\cdot} \, n_{\cdot j}}{n}, \qquad \mathrm{df} = 9"
                ),
                Md(
                    "With no persistence every row is about 25% in each column. Studies of Indian equity "
                    "funds find weak short-run persistence at best and none at one year, so this test runs on "
                    "your own data per category rather than assuming either way."
                ),
            ),
        ),
        Section(
            title="Luck versus skill",
            status=Status.PLANNED,
            blocks=(
                Md("If no fund in a category of $N$ had skill, about 2.5% would still show $t > 1.96$ by chance:"),
                Eq(
                    r"\mathbb{E}\left[ \#\{ t_j > 1.96 \} \mid \alpha_j = 0 \;\, \forall j \right] "
                    r"= N \left( 1 - \Phi(1.96) \right) \approx 0.025 \, N"
                ),
                Md(
                    "The category view will compare the observed count with that baseline, and apply the "
                    "Benjamini-Hochberg false discovery rate: sort p-values "
                    "$p_{(1)} \\le \\dots \\le p_{(N)}$ and keep the largest $k$ with "
                    "$p_{(k)} \\le k q / N$ (Barras, Scaillet and Wermers 2010)."
                ),
            ),
        ),
        Section(
            title="The scorecard",
            status=Status.PLANNED,
            blocks=(
                Md(
                    "Modelled on how institutional raters (Morningstar's People, Process, Parent, Price) "
                    "combine evidence, restricted to pillars our data supports. Each pillar is a category "
                    "percentile $P_p$; the weights $w_p$ are adjustable:"
                ),
                Eq(
                    r"S = \sum_{p} w_p \, P_p, \qquad "
                    r"\left(w_{\mathrm{price}}, w_{\mathrm{process}}, w_{\mathrm{reliability}}, w_{\mathrm{parent}}\right) "
                    r"= \left(0.30, \, 0.40, \, 0.20, \, 0.10\right)"
                ),
                Diagram(SCORECARD, height=300),
                Md(
                    "- **Price**: fees are the most reliable predictor of relative performance.\n"
                    "- **Process**: gross IR over 5 years (3 when younger), fees excluded.\n"
                    "- **Reliability**: mean rank of selection-alpha $t$, beat rate and inverted down capture.\n"
                    "- **Parent**: share of the AMC's equity funds beating their TRI over 3 years.\n"
                    "- No score under 3 years of history; flags for closet indexing "
                    "($R^2_{\\mathrm{style}} > 0.97$), oversized small/mid-cap funds and price-basis benchmarks."
                ),
            ),
        ),
    ),
)

TABS: tuple[Tab, ...] = (_RETURNS, _RISK, _STYLE, _PEERS)

INDEX: tuple[IndexRow, ...] = (
    IndexRow("Returns", "CAGR 1/3/5/10Y", "cagr_*", "daily NAV", "Screener", Status.LIVE, _RETURNS.title),
    IndexRow(
        "Returns", "Rolling CAGR min / median / max", "rolling_*", "daily NAV", "Screener", Status.LIVE, _RETURNS.title
    ),
    IndexRow(
        "Benchmark",
        "Alpha, beta, R², tracking error (1Y)",
        "alpha_1y, beta_1y, r2_1y, tracking_error_1y",
        "daily, TRI after recompute",
        "Screener",
        Status.LIVE,
        _RETURNS.title,
    ),
    IndexRow(
        "Benchmark",
        "TRI vs price basis",
        "benchmark_symbol, benchmark_basis",
        "index_tri",
        "metrics cache",
        Status.COMPUTED,
        _RETURNS.title,
    ),
    IndexRow(
        "Benchmark",
        "Excess return, TE, IR, gross IR",
        "excess_3y, excess_5y, te_3y, ir_3y, ir_5y, gross_ir_3y",
        "weekly",
        "metrics cache",
        Status.COMPUTED,
        _RETURNS.title,
    ),
    IndexRow(
        "Benchmark",
        "Alpha, beta (3Y)",
        "alpha_3y, beta_3y",
        "daily, 756 days",
        "metrics cache",
        Status.COMPUTED,
        _RETURNS.title,
    ),
    IndexRow(
        "Benchmark",
        "Up / down capture",
        "up_capture_3y, down_capture_3y",
        "monthly",
        "metrics cache",
        Status.COMPUTED,
        _RETURNS.title,
    ),
    IndexRow(
        "Benchmark",
        "Rolling 1Y beat rate",
        "beat_rate_1y_windows",
        "daily, full history",
        "metrics cache",
        Status.COMPUTED,
        _RETURNS.title,
    ),
    IndexRow(
        "Risk",
        "Sharpe, Sortino, vol, max DD (1Y)",
        "sharpe_1y, sortino_1y, vol_1y, max_dd_1y",
        "daily",
        "Screener, Risk map",
        Status.LIVE,
        _RISK.title,
    ),
    IndexRow(
        "Risk",
        "Sharpe, Sortino, vol, max DD (3Y)",
        "sharpe_3y, sortino_3y, vol_3y, max_dd_3y",
        "daily, 756 days",
        "metrics cache",
        Status.COMPUTED,
        _RISK.title,
    ),
    IndexRow("Risk", "Probabilistic Sharpe", "psr_3y", "weekly", "metrics cache", Status.COMPUTED, _RISK.title),
    IndexRow(
        "Risk",
        "Deflated Sharpe for best-of-N",
        "expected_max_sharpe",
        "per category",
        "Category lens",
        Status.PLANNED,
        _RISK.title,
    ),
    IndexRow(
        "Style",
        "Factor style weights",
        "style_weights_3y",
        "weekly, 7 factors + cash",
        "metrics cache",
        Status.COMPUTED,
        _STYLE.title,
    ),
    IndexRow(
        "Style",
        "Selection alpha, t-stat, R²",
        "style_alpha_3y, style_alpha_t_3y, style_r2_3y",
        "weekly",
        "metrics cache",
        Status.COMPUTED,
        _STYLE.title,
    ),
    IndexRow(
        "Flows",
        "Net flows, flow %",
        "flow_cr, flow_pct",
        "quarterly AMFI AUM",
        "services/mf/flows.py",
        Status.COMPUTED,
        _PEERS.title,
    ),
    IndexRow(
        "Peers", "Category percentile ranks", "planned", "sub-category", "Screen tab", Status.PLANNED, _PEERS.title
    ),
    IndexRow(
        "Peers", "Quartile persistence test", "planned", "calendar years", "Category lens", Status.PLANNED, _PEERS.title
    ),
    IndexRow(
        "Peers", "Luck vs skill count, FDR", "planned", "per category", "Category lens", Status.PLANNED, _PEERS.title
    ),
    IndexRow(
        "Peers", "Composite scorecard", "planned", "category percentiles", "Screen tab", Status.PLANNED, _PEERS.title
    ),
)

REFERENCES: tuple[Reference, ...] = (
    Reference(
        "Fees are the most reliable predictor of future relative returns.",
        "Price pillar; fee-vs-alpha fit per category.",
        "Kinnel (Morningstar, 2016); Carhart (1997)",
        "https://www.morningstar.com/funds/fund-fees-predict-future-success-or-failure",
    ),
    Reference(
        "Past winners stop winning once stock momentum is controlled; US persistence vanished after 1994.",
        "Rank on factor-adjusted, multi-year measures, not 1Y returns.",
        "Carhart (1997); Choi and Zhao (2020)",
        "https://nber.org/papers/w26707",
    ),
    Reference(
        "Most Indian active funds trail their index over 3 to 10 years.",
        "Excess return is always against a TRI; '% beating the index' per category.",
        "SPIVA India Scorecard, year-end 2025",
        "https://www.spglobal.com/spdji/en/spiva/article/spiva-india-year-end-2025/",
    ),
    Reference(
        "Weak short-run persistence in Indian equity funds, none at one year.",
        "Persistence is tested on our own data, not assumed.",
        "Guha Deb, Banerjee and Chakrabarti (IIMB Management Review)",
        "https://www.iimb.ac.in/imr/previous-issues/persistence-june-2019.php",
    ),
    Reference(
        "Low R² plus high alpha predicts future alpha.",
        "Store style R²; R²-vs-alpha quadrant.",
        "Amihud and Goyenko (2013), Review of Financial Studies",
        "https://ideas.repec.org/a/oup/rfinst/v26y2013i3p667-694.html",
    ),
    Reference(
        "A fund's effective asset mix can be inferred from its returns alone.",
        "Constrained style regression on factor TRIs.",
        "Sharpe (1992); Ben Dor and Jagannathan (2002)",
        "https://www.nber.org/system/files/working_papers/w9111/w9111.pdf",
    ),
    Reference(
        "Many significant alphas are luck once you test hundreds of funds.",
        "Alpha t-stats and a false-discovery count per category.",
        "Barras, Scaillet and Wermers (2010)",
        "https://terpconnect.umd.edu/~wermers/FDR_published.pdf",
    ),
    Reference(
        "Sharpe ratios need correcting for non-normal returns and best-of-N selection.",
        "PSR column; deflated Sharpe for the top fund.",
        "Bailey and López de Prado (2014)",
        "https://papers.ssrn.com/abstract=2460551",
    ),
    Reference(
        "Capture ratios persist only weakly and largely duplicate beta.",
        "Shown, but weighted low.",
        "Marlo and Stark (2019); Gottesman and Morey (2021)",
        "https://401kspecialistmag.com/the-performance-predictor-401k-fiduciaries-may-be-overlooking/",
    ),
    Reference(
        "Fund size erodes returns where liquidity is thin; flows chase past returns.",
        "AUM and flow columns; size flag for small/mid caps.",
        "Chen, Hong, Huang and Kubik (2004); Frazzini and Lamont (2008)",
        "https://nber.org/papers/w11526",
    ),
    Reference(
        "Active share's predictive power is disputed.",
        "Not implemented.",
        "Frazzini, Friedman and Pomorski (AQR, 2016)",
        "https://www.aqr.com/Insights/Research/Journal-Article/Deactivating-Active-Share",
    ),
    Reference(
        "Institutional raters score process on gross-of-fee information ratio and price fees separately.",
        "Scorecard pillars: Price, Process, Reliability, Parent.",
        "Morningstar Medalist Rating methodology",
        "https://www.morningstar.com/funds/inside-morningstars-quantitative-medalist-rating-tuneup",
    ),
)
