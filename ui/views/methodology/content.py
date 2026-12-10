"""Methodology page content as data: an index of what is implemented, and the maths behind it, built up from basics.

Prose is markdown with inline `$...$` KaTeX; display equations are bare LaTeX for `st.latex`; diagrams are mermaid.
Every section with an equation carries a `Where` legend that spells out each symbol and abbreviation in full.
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


@dataclass(frozen=True, slots=True)
class Where:
    terms: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class Example:
    text: str


@dataclass(frozen=True, slots=True)
class Diagram:
    code: str
    height: int


@dataclass(frozen=True, slots=True)
class Callout:
    text: str
    kind: CalloutKind = CalloutKind.INFO


Block = Md | Eq | Where | Example | Diagram | Callout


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
class Abbreviation:
    short: str
    full: str
    meaning: str


@dataclass(frozen=True, slots=True)
class Symbol:
    latex: str
    name: str
    meaning: str


@dataclass(frozen=True, slots=True)
class Reference:
    finding: str
    consequence: str
    source: str
    url: str


LEARNING_PATH = """flowchart LR
  A["1 Returns<br/>how much did the fund make?"] --> B["2 Risk<br/>how bumpy was the ride?"]
  B --> C["3 Benchmarks<br/>better than just buying the index?"]
  C --> D["4 Risk-adjusted<br/>return per unit of risk"]
  D --> E["5 Style and skill<br/>style, luck or real skill?"]
  E --> F["6 Peers and score<br/>which fund to pick?"]
"""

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
  P["Price index<br/>P(t)"] -->|"+ dividends D(t) reinvested"| T["Total Return Index<br/>TRI(t)"]
  F["Fund NAV<br/>dividends already inside"] --> C{"Compare fund<br/>against"}
  C -->|"price index"| B1["Benchmark misses the dividend yield d<br/>alpha overstated by about beta x d"]
  C -->|"TRI"| B2["Like for like<br/>alpha is the true value added"]
"""

DECOMPOSITION = """flowchart LR
  R["Fund weekly return<br/>net of TER"] --> S["Style return<br/>sum of w_k x factor TRI<br/>buyable with index funds"]
  R --> A["Selection alpha<br/>mean of the residual<br/>what the manager added"]
  R --> N["Residual noise<br/>tracking error of selection"]
  S --> Q1["Large, Mid, Small,<br/>Value, Momentum,<br/>Quality, LowVol, Cash"]
  A --> Q2["t-statistic: is it more<br/>than luck?"]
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
  D -->|"no"| F{"Selection alpha t-statistic<br/>above 2?"}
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
    title="1 · Returns",
    intro="How much did the fund make? Everything on this page is built from one number: the fund's daily NAV.",
    sections=(
        Section(
            title="Net Asset Value (NAV)",
            status=Status.LIVE,
            blocks=(
                Md(
                    "A mutual fund's **Net Asset Value (NAV)** is the price of one unit of the fund: the market value "
                    "of everything the fund owns, minus what it owes (including its fees), divided by the number of "
                    "units. Fund houses publish it once a day after the market closes. Because fees are taken out "
                    "before the NAV is struck, every return on this page is already **net of fees**."
                ),
            ),
        ),
        Section(
            title="Daily return",
            status=Status.LIVE,
            blocks=(
                Md("In words, a day's return is how much the NAV grew since the previous trading day:"),
                Eq(r"\text{daily return} = \frac{\text{today's NAV}}{\text{previous trading day's NAV}} - 1"),
                Md("The same thing in symbols:"),
                Eq(r"r_t = \frac{\mathrm{NAV}_t}{\mathrm{NAV}_{t-1}} - 1"),
                Where(
                    (
                        (r"r_t", "the fund's return on trading day $t$, written as a decimal (0.015 means 1.5%)"),
                        (r"\mathrm{NAV}_t", "Net Asset Value per unit at the close of day $t$"),
                        (r"t,\; t-1", "a trading day, and the trading day before it"),
                    )
                ),
                Example("The NAV goes from 100.00 to 101.50. The daily return is $101.5 / 100 - 1 = 0.015$, or +1.5%."),
            ),
        ),
        Section(
            title="Compounding: returns multiply, they do not add",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Each day's gain is earned on top of the previous days' gains, so returns over several days are "
                    "combined by **multiplying** growth factors $(1 + r)$, not by adding the returns:"
                ),
                Eq(
                    r"R_{a \to b} = (1 + r_a)(1 + r_{a+1}) \cdots (1 + r_b) - 1 = \prod_{t=a}^{b} \left(1 + r_t\right) - 1"
                ),
                Where(
                    (
                        (r"R_{a \to b}", "the total return from day $a$ to day $b$"),
                        (
                            r"\prod_{t=a}^{b}",
                            "capital pi, 'product': multiply the terms for every day $t$ from $a$ to $b$",
                        ),
                        (r"1 + r_t", "the growth factor for day $t$ (1.015 for a +1.5% day)"),
                    )
                ),
                Example(
                    "A fund gains 10% one day and loses 10% the next. Adding would suggest 0%, but the truth is "
                    "$1.10 \\times 0.90 - 1 = -0.01$, a 1% loss."
                ),
                Md(
                    "Comparisons against an index use **weekly** returns, compounded the same way over the trading "
                    "days of each week (weeks end on Friday). A fund's foreign holdings, bond prices and thinly "
                    "traded small caps can lag the index by a day; over a week those lags wash out, while three "
                    "years still give about 156 weekly observations."
                ),
                Eq(r"R_w = \prod_{t \in w} \left(1 + r_t\right) - 1"),
                Where(
                    (
                        (r"R_w", "the fund's return in week $w$"),
                        (r"t \in w", "'$t$ in $w$': every trading day $t$ that falls in week $w$"),
                    )
                ),
            ),
        ),
        Section(
            title="Annualising: Compound Annual Growth Rate (CAGR)",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Returns over different lengths of time cannot be compared directly. The **Compound Annual "
                    "Growth Rate (CAGR)** is the steady yearly rate that would turn the starting value into the "
                    "ending value:"
                ),
                Eq(
                    r"\text{CAGR} = \left( \frac{\text{ending value}}{\text{starting value}} \right)^{1 / \text{years}} - 1"
                ),
                Md("In symbols, compounding $n$ period returns and rescaling to a year:"),
                Eq(r"\text{CAGR} = \left( \prod_{i=1}^{n} \left(1 + R_i\right) \right)^{m/n} - 1"),
                Where(
                    (
                        (r"R_i", "the return of period $i$ (a day, a week or a month)"),
                        (r"n", "the number of periods measured"),
                        (r"m", "periods per year: 252 trading days, 52 weeks or 12 months"),
                        (r"m/n", "one divided by the number of years covered"),
                    )
                ),
                Example(
                    "A NAV of 100 becomes 150 after 3 years. CAGR $= 1.5^{1/3} - 1 \\approx 0.145$, about 14.5% a "
                    "year. Check: $1.145^3 \\approx 1.50$."
                ),
                Md("The screener's 1Y, 3Y, 5Y and 10Y CAGR columns are this formula over the trailing window."),
            ),
        ),
    ),
)

_RISK = Tab(
    title="2 · Risk",
    intro="How bumpy was the ride? Two funds can end at the same CAGR while one of them fell 40% on the way.",
    sections=(
        Section(
            title="Average and standard deviation",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Two numbers summarise a list of daily returns: the **average** (where returns are centred) and "
                    "the **standard deviation** (how far a typical day lands from that average):"
                ),
                Eq(
                    r"\bar r = \frac{1}{n} \sum_{t=1}^{n} r_t, \qquad "
                    r"\sigma = \sqrt{ \frac{1}{n-1} \sum_{t=1}^{n} \left(r_t - \bar r\right)^2 }"
                ),
                Where(
                    (
                        (
                            r"\bar r",
                            "'r bar', the average (mean) daily return; a bar over a symbol always means average",
                        ),
                        (r"\sum_{t=1}^{n}", "capital sigma, 'sum': add up the terms for every day $t$ from 1 to $n$"),
                        (r"\sigma", "lower-case sigma, the standard deviation: the typical size of a day's move"),
                        (
                            r"n - 1",
                            "dividing by $n - 1$ instead of $n$ corrects a small bias when estimating from a sample",
                        ),
                    )
                ),
            ),
        ),
        Section(
            title="Volatility: standard deviation per year",
            status=Status.LIVE,
            blocks=(
                Md("**Volatility** is the daily standard deviation scaled up to a year:"),
                Eq(r"\text{Volatility} = \sigma_{\text{daily}} \times \sqrt{252}"),
                Md(
                    "Why the square root? If days are independent, their **variances** (standard deviation squared) "
                    "add up, so a year's variance is 252 times a day's. Taking the square root of both sides:"
                ),
                Eq(
                    r"\sigma^2_{\text{year}} = 252 \, \sigma^2_{\text{daily}} \quad \Longrightarrow \quad \sigma_{\text{year}} = \sqrt{252} \; \sigma_{\text{daily}}"
                ),
                Where(
                    (
                        (r"\sigma^2", "the variance, standard deviation squared"),
                        (r"252", "the number of trading days in a year"),
                    )
                ),
                Example(
                    "If a fund's typical daily move is 1%, its volatility is $1\\% \\times \\sqrt{252} \\approx "
                    "1\\% \\times 15.87 \\approx 15.9\\%$ a year."
                ),
                Md("The screener shows this as `vol_1y` over one year and `vol_3y` over three."),
            ),
        ),
        Section(
            title="Downside volatility",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Investors mind falls more than rises. **Downside volatility** measures the spread of the losing "
                    "days only:"
                ),
                Eq(r"\sigma_{\text{down}} = \sqrt{252} \; \operatorname{sd}\left\{ r_t : r_t < 0 \right\}"),
                Where(
                    (
                        (r"\operatorname{sd}\{\dots\}", "the standard deviation of just the values inside the braces"),
                        (r"\{ r_t : r_t < 0 \}", "'the returns $r_t$ such that $r_t$ is below zero': the losing days"),
                    )
                ),
            ),
        ),
        Section(
            title="Drawdown",
            status=Status.LIVE,
            blocks=(
                Md(
                    "A **drawdown** is how far the NAV sits below its highest point so far. The **maximum "
                    "drawdown** is the worst such fall over the period:"
                ),
                Eq(
                    r"\text{Drawdown}_t = \frac{\mathrm{NAV}_t}{\max_{s \le t} \mathrm{NAV}_s} - 1, \qquad "
                    r"\text{Maximum drawdown} = \min_{t} \; \text{Drawdown}_t"
                ),
                Where(
                    (
                        (
                            r"\max_{s \le t} \mathrm{NAV}_s",
                            "the highest NAV on any day $s$ up to and including day $t$",
                        ),
                        (r"\min_{t}", "the smallest (most negative) value across all days $t$"),
                    )
                ),
                Example(
                    "The NAV peaks at 120 and later falls to 90. Drawdown $= 90 / 120 - 1 = -25\\%$. Getting back "
                    "to 120 then needs a $120 / 90 - 1 \\approx +33\\%$ gain."
                ),
            ),
        ),
        Section(
            title="The risk-free rate",
            status=Status.LIVE,
            blocks=(
                Md(
                    "The **risk-free rate** is what money earns with no risk at all, such as Treasury bills. Any "
                    "fund has to beat it to be worth its risk. The app uses 6% a year for funds and converts it to "
                    "a daily rate by compounding, not by simple division:"
                ),
                Eq(r"r_f^{d} = \left(1 + r_f\right)^{1/252} - 1"),
                Where(
                    (
                        (r"r_f", "the annual risk-free rate, 0.06"),
                        (r"r_f^{d}", "the equivalent daily risk-free rate"),
                    )
                ),
                Example(
                    "$1.06^{1/252} - 1 \\approx 0.000231$, or 0.0231% a day. Compounded over 252 days this gives "
                    "back exactly 6%."
                ),
            ),
        ),
    ),
)

_BENCHMARKS = Tab(
    title="3 · Benchmarks",
    intro=(
        "Was the fund better than simply buying its index? Every active fund should be judged against the cheap "
        "alternative it is trying to beat."
    ),
    sections=(
        Section(
            title="What a benchmark is",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Each fund is compared with the index that matches its Securities and Exchange Board of India "
                    "(SEBI) sub-category, unless its own factsheet names a benchmark: Large Cap funds with the "
                    "Nifty 100, Mid Cap with the Nifty Midcap 150, Small Cap with the Nifty Smallcap 250, and Flexi "
                    "Cap, Multi Cap, Equity Linked Savings Scheme (ELSS) and most other equity funds with the "
                    "Nifty 500. Debt and arbitrage funds, and gold or silver funds, get no equity benchmark even "
                    "when their factsheet names one. Index funds, Exchange Traded Funds (ETFs) and funds of funds "
                    "use their factsheet index when it can be matched, and otherwise get none rather than a guess."
                ),
            ),
        ),
        Section(
            title="Total Return Index (TRI) versus price index",
            status=Status.LIVE,
            blocks=(
                Md(
                    "A **price index** follows only the share prices. A **Total Return Index (TRI)** also reinvests "
                    "the dividends the companies pay. A fund's NAV grows with the dividends its holdings pay, so "
                    "the fair comparison is with the TRI:"
                ),
                Eq(r"\mathrm{TRI}_t = \mathrm{TRI}_{t-1} \times \frac{P_t + D_t}{P_{t-1}}"),
                Where(
                    (
                        (r"\mathrm{TRI}_t", "the Total Return Index level on day $t$"),
                        (r"P_t", "the price index level on day $t$"),
                        (r"D_t", "dividends paid by the index's companies on day $t$, in index points"),
                    )
                ),
                Md(
                    "Comparing a fund with the price index hands it a free head start equal to the dividend yield. "
                    "Since alpha (explained below) is return minus beta times the benchmark's return:"
                ),
                Eq(r"\alpha^{\text{price}} - \alpha^{\text{TRI}} \approx \beta \times d"),
                Where(
                    (
                        (
                            r"\alpha^{\text{price}}, \; \alpha^{\text{TRI}}",
                            "alpha measured against the price index, and against the TRI",
                        ),
                        (r"\beta", "the fund's beta, close to 1 for most equity funds"),
                        (r"d", "the index's dividend yield, about 1 to 1.5% a year for Indian large caps"),
                    )
                ),
                Example(
                    "In a year the Nifty price index rises 10% and its companies pay 1.3% in dividends, so the TRI "
                    "rises about 11.3%. A fund that returned 11% looks 1% ahead of the price index but is really "
                    "0.3% behind the TRI."
                ),
                Diagram(TRI_VS_PRICE, height=250),
                Md(
                    "`benchmark_total_returns` loads the TRI from the database, fetching only missing days. When an "
                    "index has no TRI series (BSE or foreign indices) it falls back to the price index and records "
                    "`benchmark_basis = price`, so you can see which funds still carry the bias."
                ),
            ),
        ),
        Section(
            title="Excess return",
            status=Status.LIVE,
            blocks=(
                Md("**Excess return** is how much more per year the fund made than its benchmark TRI:"),
                Eq(r"\text{Excess return} = \text{CAGR}_{\text{fund}} - \text{CAGR}_{\text{benchmark}}"),
                Where(
                    (
                        (r"\text{CAGR}_{\text{fund}}", "the fund's Compound Annual Growth Rate over the window"),
                        (r"\text{CAGR}_{\text{benchmark}}", "the benchmark TRI's CAGR over exactly the same dates"),
                    )
                ),
                Example(
                    "Over 3 years the fund compounds at 14% and its benchmark TRI at 12%: excess return is +2% a year."
                ),
                Md("Stored as `excess_3y` and `excess_5y`."),
            ),
        ),
        Section(
            title="Tracking error",
            status=Status.LIVE,
            blocks=(
                Md(
                    "**Tracking error** measures how far the fund wanders from its benchmark: the volatility of the "
                    "weekly gap between the two."
                ),
                Eq(r"\text{Tracking error} = \sqrt{52} \times \sigma\!\left( R_{f,i} - R_{b,i} \right)"),
                Where(
                    (
                        (r"R_{f,i}, \; R_{b,i}", "the fund's and the benchmark's return in week $i$"),
                        (r"\sigma(\dots)", "the standard deviation of the weekly gaps"),
                        (r"\sqrt{52}", "scales the weekly figure to a year, as volatility does with 252 days"),
                    )
                ),
                Example(
                    "The weekly gaps have a standard deviation of 0.55%. Tracking error $= 0.55\\% \\times "
                    "\\sqrt{52} \\approx 0.55\\% \\times 7.21 \\approx 4.0\\%$ a year. Index funds sit near 0.1%."
                ),
            ),
        ),
        Section(
            title="Information ratio",
            status=Status.LIVE,
            blocks=(
                Md(
                    "The **Information Ratio (IR)** is excess return per unit of tracking error: how much extra the "
                    "manager earned for each unit of risk taken by deviating from the index."
                ),
                Eq(
                    r"\text{Information ratio} = \frac{\text{Excess return}}{\text{Tracking error}}, \qquad "
                    r"\text{Gross information ratio} = \frac{\text{Excess return} + \text{TER}}{\text{Tracking error}}"
                ),
                Where(
                    (
                        (r"\text{TER}", "Total Expense Ratio, the fund's annual fee as a decimal (0.01 for 1%)"),
                        (r"\text{Gross}", "before fees: the fee is added back to the excess return"),
                    )
                ),
                Example(
                    "Excess return +2%, tracking error 4%: information ratio $= 2 / 4 = 0.5$. With a 1% TER the "
                    "gross information ratio is $(2 + 1) / 4 = 0.75$."
                ),
                Md(
                    "The gross version separates the manager's process from the price you pay for it. Morningstar "
                    "scores its Process pillar on the gross figure and prices fees separately; the planned "
                    "scorecard does the same, so fees are not counted twice. Stored as `ir_3y`, `ir_5y` and "
                    "`gross_ir_3y`."
                ),
            ),
        ),
        Section(
            title="Correlation, beta, alpha and R squared",
            status=Status.LIVE,
            blocks=(
                Md(
                    "These four come from the **Capital Asset Pricing Model (CAPM)** idea: a fund's daily return is "
                    "partly the market's move (scaled by beta) and partly its own. They build on each other."
                ),
                Md(
                    "**Correlation** says how closely two series move together, from -1 (opposite) to +1 (in lockstep):"
                ),
                Eq(
                    r"\operatorname{Corr}\left(r_f, r_b\right) = \frac{\operatorname{Cov}\left(r_f, r_b\right)}{\sigma_f \, \sigma_b}"
                ),
                Md("**Beta** says how much the fund moves, on average, for each 1% move in the benchmark:"),
                Eq(r"\beta = \frac{\operatorname{Cov}\left(r_f, r_b\right)}{\operatorname{Var}\left(r_b\right)}"),
                Md(
                    "**Alpha** is the yearly return left over after allowing for beta, and **R squared** is the "
                    "share of the fund's daily ups and downs that the benchmark explains:"
                ),
                Eq(
                    r"\alpha = 252 \times \left( \bar r_f - \beta \, \bar r_b \right), \qquad "
                    r"R^2 = \operatorname{Corr}\left(r_f, r_b\right)^2"
                ),
                Where(
                    (
                        (r"r_f, \; r_b", "the fund's and the benchmark's daily returns"),
                        (
                            r"\operatorname{Cov}",
                            "covariance: the average product of the two series' distances from their own averages; positive when they move together",
                        ),
                        (
                            r"\operatorname{Var}\left(r_b\right)",
                            "variance of the benchmark, its standard deviation squared, $\\sigma_b^2$",
                        ),
                        (
                            r"\sigma_f, \; \sigma_b",
                            "the standard deviations of the fund's and the benchmark's daily returns",
                        ),
                        (r"\operatorname{Corr}", "correlation, between -1 and +1"),
                        (r"\beta", "beta: 1.2 means the fund tends to move 1.2% when the benchmark moves 1%"),
                        (r"\bar r_f, \; \bar r_b", "average daily returns of the fund and the benchmark"),
                        (r"\alpha", "alpha, annualised by multiplying the daily figure by 252"),
                        (r"R^2", "R squared, from 0 (unrelated) to 1 (moves exactly with the benchmark)"),
                    )
                ),
                Example(
                    "Roughly, with yearly figures: a fund with beta 1.1 returns 15% while its benchmark returns "
                    "12%. Beta alone predicts $1.1 \\times 12\\% = 13.2\\%$, so alpha $\\approx 15\\% - 13.2\\% = "
                    "+1.8\\%$. An R squared of 0.95 says 95% of its daily variation is just the benchmark."
                ),
                Callout(
                    "This alpha uses raw returns. The textbook Jensen's alpha subtracts the risk-free rate from both "
                    "sides first; the two differ by $(1 - \\beta) \\times r_f$. That is tiny when beta is near 1 but "
                    "about 1.2% a year for a beta of 0.8 at a 6% risk-free rate. The style-analysis alpha in tab 5 "
                    "is the better measure of skill.",
                    CalloutKind.WARNING,
                ),
                Md(
                    "Stored as `alpha_1y`, `beta_1y`, `r2_1y` and `tracking_error_1y` (one year) and `alpha_3y`, "
                    "`beta_3y` (three years)."
                ),
            ),
        ),
        Section(
            title="Up and down capture",
            status=Status.LIVE,
            blocks=(
                Md(
                    "**Up capture** asks what share of the benchmark's rising months the fund kept; **down capture** "
                    "asks what share of its falling months the fund suffered. Each compares the average (geometric) "
                    "monthly return of fund and benchmark over those months:"
                ),
                Eq(
                    r"\text{Up capture} = \frac{\left( \prod_{i \in U} \left(1 + R_{f,i}\right) \right)^{1/|U|} - 1}"
                    r"{\left( \prod_{i \in U} \left(1 + R_{b,i}\right) \right)^{1/|U|} - 1}"
                ),
                Where(
                    (
                        (r"U", "the set of months over the last 3 years in which the benchmark rose"),
                        (r"|U|", "the number of such months"),
                        (r"R_{f,i}, \; R_{b,i}", "the fund's and the benchmark's return in month $i$"),
                        (
                            r"(\dots)^{1/|U|} - 1",
                            "the geometric average: the steady monthly rate giving the same total",
                        ),
                    )
                ),
                Md("Down capture is the same formula over the months the benchmark fell."),
                Example(
                    "In up months the benchmark averaged +3.0% and the fund +2.7%: up capture $= 2.7 / 3.0 = "
                    "0.90$. In down months the benchmark averaged -4.0% and the fund -3.0%: down capture $= "
                    "0.75$. The fund kept 90% of the gains and took 75% of the falls."
                ),
                Md(
                    "Evidence that capture ratios predict future returns is weak and overlaps with beta, so they "
                    "are shown as descriptions and weigh little in the score."
                ),
            ),
        ),
        Section(
            title="Rolling beat rate",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Look at every one-year stretch in the fund's history, ending on each trading day. In what share "
                    "of them did the fund beat its benchmark TRI?"
                ),
                Eq(
                    r"\text{Beat rate} = \frac{1}{|T|} \sum_{t \in T} "
                    r"\mathbf{1}\!\left[ \frac{\mathrm{NAV}_t}{\mathrm{NAV}_{t-252}} > \frac{B_t}{B_{t-252}} \right]"
                ),
                Where(
                    (
                        (r"T", "every trading day that has a full year of history behind it"),
                        (r"|T|", "the number of such days"),
                        (r"B_t", "the benchmark TRI level on day $t$"),
                        (r"\mathbf{1}[\dots]", "the indicator: 1 if the statement inside is true, 0 if not"),
                    )
                ),
                Example(
                    "A fund has 1,000 one-year windows and was ahead of its TRI in 640 of them: beat rate 0.64. A "
                    "coin flip would give about 0.5. Neighbouring windows overlap almost entirely, so this describes "
                    "consistency rather than proving it."
                ),
            ),
        ),
    ),
)

_RISK_ADJUSTED = Tab(
    title="4 · Risk-adjusted",
    intro=(
        "Return per unit of risk. Combines tab 1 (return), tab 2 (risk) and the risk-free rate, then asks how much "
        "to trust the answer."
    ),
    sections=(
        Section(
            title="Sharpe ratio",
            status=Status.LIVE,
            blocks=(
                Md("The **Sharpe ratio** is the return above the risk-free rate, per unit of volatility:"),
                Eq(r"\text{Sharpe ratio} = \frac{\text{return} - \text{risk-free rate}}{\text{volatility}}"),
                Md("Computed from daily returns and scaled to a year:"),
                Eq(r"\mathrm{SR} = \sqrt{252} \times \frac{\overline{r_t - r_f^{d}}}{\sigma\left(r_t\right)}"),
                Where(
                    (
                        (r"\mathrm{SR}", "Sharpe Ratio"),
                        (r"\overline{r_t - r_f^{d}}", "the average daily return in excess of the daily risk-free rate"),
                        (r"\sigma(r_t)", "the standard deviation of daily returns"),
                        (
                            r"\sqrt{252}",
                            "the average grows by 252 over a year but the standard deviation only by $\\sqrt{252}$, so their ratio grows by $\\sqrt{252}$",
                        ),
                    )
                ),
                Example(
                    "A fund returns 14% a year with 16% volatility while cash pays 6%: Sharpe $= (14 - 6) / 16 = "
                    "0.5$. Each unit of risk earned half a unit of extra return."
                ),
                Callout(
                    "Fixed on 2026-12-06: every Sharpe and Sortino in the app had passed an already-daily rate to "
                    "the quantstats library, which converted it to daily a second time. The effective risk-free rate "
                    "was about 0.02% a year instead of 6%, inflating Sharpe by roughly $r_f / \\sigma$, about 0.4 "
                    "for a fund with 15% volatility.",
                    CalloutKind.WARNING,
                ),
            ),
        ),
        Section(
            title="Sortino ratio",
            status=Status.LIVE,
            blocks=(
                Md("The **Sortino ratio** is the Sharpe ratio with only harmful volatility in the denominator:"),
                Eq(
                    r"\text{Sortino} = \sqrt{252} \times \frac{\overline{r_t - r_f^{d}}}"
                    r"{\sqrt{ \frac{1}{n} \sum_{t=1}^{n} \min\left(r_t - r_f^{d}, \, 0\right)^2 }}"
                ),
                Where(
                    (
                        (
                            r"\min(x, 0)",
                            "keeps $x$ when it is negative and replaces it with 0 otherwise, so only days below the risk-free rate count",
                        ),
                        (r"n", "the number of days"),
                    )
                ),
                Example("Same fund, with a downside deviation of 10%: Sortino $= (14 - 6) / 10 = 0.8$."),
            ),
        ),
        Section(
            title="Probabilistic Sharpe Ratio (PSR)",
            status=Status.LIVE,
            blocks=(
                Md(
                    "A Sharpe ratio measured over three years is only an estimate; a lucky stretch can produce a good "
                    "number. The **Probabilistic Sharpe Ratio (PSR)** of Bailey and López de Prado turns it into a "
                    "probability that the *true* Sharpe ratio is above a threshold, allowing for how much data there "
                    "is and for lopsided or fat-tailed returns:"
                ),
                Eq(
                    r"\mathrm{PSR} = \Phi\!\left( \frac{\left(\widehat{\mathrm{SR}} - \mathrm{SR}^*\right)\sqrt{n - 1}}"
                    r"{\sqrt{1 - \hat\gamma_3 \, \widehat{\mathrm{SR}} + \frac{\hat\gamma_4 - 1}{4} \, \widehat{\mathrm{SR}}^2}} \right)"
                ),
                Where(
                    (
                        (
                            r"\widehat{\mathrm{SR}}",
                            "the measured weekly Sharpe ratio; a hat means 'estimated from data'",
                        ),
                        (r"\mathrm{SR}^*", "the threshold to beat; 0 here, meaning 'better than cash'"),
                        (r"n", "the number of weekly returns, about 156 in three years"),
                        (r"\hat\gamma_3", "skewness: negative when large falls are more common than large rises"),
                        (r"\hat\gamma_4", "kurtosis: how fat the tails are; 3 for a normal bell curve"),
                        (
                            r"\Phi",
                            "the standard normal cumulative distribution: turns a z-score into a probability ($\\Phi(0) = 0.5$, $\\Phi(1.64) \\approx 0.95$)",
                        ),
                    )
                ),
                Example(
                    "An annual Sharpe of 0.5 is $0.5 / \\sqrt{52} \\approx 0.069$ a week. Over 156 normally "
                    "distributed weeks the z-score is about $0.069 \\times \\sqrt{155} \\approx 0.86$, so PSR "
                    "$\\approx \\Phi(0.86) \\approx 0.81$: about 81% confidence that the fund truly beats cash on a "
                    "risk-adjusted basis."
                ),
                Md("Stored as `psr_3y`. Negative skew and fat tails, common in small caps and credit funds, lower it."),
            ),
        ),
        Section(
            title="Deflated Sharpe: the best of many funds",
            status=Status.PLANNED,
            blocks=(
                Md(
                    "Pick the highest Sharpe ratio out of many funds and you partly pick luck. If none of $N$ funds "
                    "had any skill, the best of them would still be expected to show:"
                ),
                Eq(
                    r"\mathbb{E}\left[ \max_{k \le N} \widehat{\mathrm{SR}}_k \right] \approx \sqrt{V} "
                    r"\left( \left(1 - \gamma_E\right) \Phi^{-1}\!\left(1 - \frac{1}{N}\right) "
                    r"+ \gamma_E \, \Phi^{-1}\!\left(1 - \frac{1}{N e}\right) \right)"
                ),
                Where(
                    (
                        (r"\mathbb{E}[\dots]", "the expected (long-run average) value"),
                        (r"\max_{k \le N}", "the largest across funds $k = 1$ to $N$"),
                        (r"V", "the variance of the funds' measured Sharpe ratios"),
                        (r"\gamma_E", "the Euler-Mascheroni constant, about 0.5772"),
                        (r"\Phi^{-1}", "the inverse of $\\Phi$: turns a probability back into a z-score"),
                        (r"e", "Euler's number, about 2.718"),
                    )
                ),
                Example(
                    "With 100 funds whose Sharpe ratios spread with a standard deviation of 0.3, the best one is "
                    "expected to show about 0.76 from luck alone. Using that as $\\mathrm{SR}^*$ in the PSR gives the "
                    "**Deflated Sharpe Ratio (DSR)**."
                ),
            ),
        ),
    ),
)

_STYLE = Tab(
    title="5 · Style & skill",
    intro=(
        "How much of a fund's return could you have bought cheaply with index funds, and is what remains more "
        "than luck?"
    ),
    sections=(
        Section(
            title="The idea",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Any equity fund behaves partly like a mix of cheap index funds: some large caps, some small "
                    "caps, a tilt to value or momentum. That part is **style**, and you could buy it for a fraction of "
                    "the fee. Whatever the mix cannot explain is the manager's own stock **selection**."
                ),
                Diagram(DECOMPOSITION, height=250),
            ),
        ),
        Section(
            title="Returns-Based Style Analysis (Sharpe 1992)",
            status=Status.LIVE,
            blocks=(
                Md("Find the mix of factor indices whose weekly returns track the fund's most closely. In words:"),
                Eq(
                    r"\text{fund return} \approx w_1 \times \text{Large} + w_2 \times \text{Mid} + \dots "
                    r"+ w_8 \times \text{Cash}"
                ),
                Md("Formally, choose the weights that make the leftover as small and steady as possible:"),
                Eq(
                    r"\min_{w} \; \operatorname{Var}\!\left( R_f - \sum_{k=1}^{K} w_k F_k \right) "
                    r"\quad \text{subject to} \quad w_k \ge 0 \;\; \text{and} \;\; \sum_{k=1}^{K} w_k = 1"
                ),
                Where(
                    (
                        (r"\min_{w}", "choose the weights $w$ that give the smallest value"),
                        (r"R_f", "the fund's weekly returns over the last three years"),
                        (r"F_k", "the weekly total returns of factor index $k$ (table below)"),
                        (r"w_k", "the weight on factor $k$: no short positions, and all weights add up to 100%"),
                        (r"K", "the number of factors, 8 including cash"),
                    )
                ),
                Md(
                    "| Factor | Index (Total Return) |\n|---|---|\n"
                    "| Large | Nifty 50 |\n| Mid | Nifty Midcap 150 |\n| Small | Nifty Smallcap 250 |\n"
                    "| Value | Nifty500 Value 50 |\n| Momentum | Nifty200 Momentum 30 |\n"
                    "| Quality | Nifty200 Quality 30 |\n| LowVol | Nifty100 Low Volatility 30 |\n"
                    "| Cash | 6% a year |"
                ),
                Example(
                    "A flexi cap fund comes out as 60% Large, 30% Mid and 10% Cash. That mix is a portfolio you "
                    "could hold with three index funds."
                ),
                Md(
                    "Solved numerically by Sequential Least Squares Programming (SLSQP) in `style_analysis`; the "
                    "weights are stored as `style_weights_3y`. Run only for funds with an equity benchmark."
                ),
            ),
        ),
        Section(
            title="Selection alpha, t-statistic and R squared",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Each week, the part of the fund's return that the style mix did not deliver is its **selection return**:"
                ),
                Eq(r"e_i = R_{f,i} - \sum_{k} w_k^{*} F_{k,i}"),
                Md("Three numbers summarise it:"),
                Eq(
                    r"\alpha_{\text{sel}} = 52 \times \bar e, \qquad "
                    r"t = \frac{\bar e}{s_e / \sqrt{n}}, \qquad "
                    r"R^2_{\text{style}} = 1 - \frac{\operatorname{Var}(e)}{\operatorname{Var}\left(R_f\right)}"
                ),
                Where(
                    (
                        (r"e_i", "the selection return in week $i$"),
                        (r"w_k^{*}", "the best-fitting weights from the style analysis"),
                        (r"\bar e", "the average weekly selection return"),
                        (
                            r"\alpha_{\text{sel}}",
                            "selection alpha: the average scaled to a year; NAVs are net of fees, so this is after fees",
                        ),
                        (r"s_e", "the standard deviation of the weekly selection returns"),
                        (r"s_e / \sqrt{n}", "the standard error: how uncertain the average is after $n$ weeks"),
                        (r"t", "the t-statistic: signal (the average) divided by noise (its standard error)"),
                        (r"R^2_{\text{style}}", "the share of the fund's weekly variation that the style mix explains"),
                    )
                ),
                Example(
                    "A fund's selection return averages 0.04% a week (about 2.1% a year) with a weekly standard "
                    "deviation of 0.8%. Over 156 weeks the standard error is $0.8\\% / \\sqrt{156} \\approx "
                    "0.064\\%$, so $t \\approx 0.04 / 0.064 \\approx 0.62$. Two percent a year sounds good, but at "
                    "this noise level it cannot be told apart from luck; it would take $t$ above about 2."
                ),
                Md(
                    "- `style_alpha_3y`, `style_alpha_t_3y` and `style_r2_3y` store the three numbers.\n"
                    "- Amihud and Goyenko (2013) found that **low R squared together with high alpha** predicts "
                    "future alpha: a manager who is selective, not a disguised index fund.\n"
                    "- An $R^2_{\\text{style}}$ above about 0.97 with no positive alpha marks a **closet indexer**: "
                    "index-fund behaviour at active-fund fees."
                ),
            ),
        ),
        Section(
            title="Reading a fund",
            status=Status.LIVE,
            blocks=(
                Md("How the numbers from tabs 1 to 5 combine when judging one fund:"),
                Diagram(READING_A_FUND, height=330),
            ),
        ),
    ),
)

_PEERS = Tab(
    title="6 · Peers & score",
    intro=(
        "Numbers only mean something next to the right peers. These pieces rank funds within their sub-category, "
        "test whether winners stay winners, and combine the evidence into one transparent score."
    ),
    sections=(
        Section(
            title="Net flows from Assets Under Management (AUM)",
            status=Status.LIVE,
            blocks=(
                Md(
                    "The Association of Mutual Funds in India (AMFI) publishes each fund's **Average Assets Under "
                    "Management (AAUM)** every quarter. Growth the NAV explains is market movement; the rest is new "
                    "money coming in or going out:"
                ),
                Eq(
                    r"\text{Flow}_q = A_q - A_{q-1} \times \frac{\overline{\mathrm{NAV}}_q}{\overline{\mathrm{NAV}}_{q-1}}, "
                    r"\qquad \text{Flow \%}_q = \frac{\text{Flow}_q}{A_{q-1}}"
                ),
                Where(
                    (
                        (r"A_q", "average AUM in quarter $q$, in ₹ crore"),
                        (r"\overline{\mathrm{NAV}}_q", "the fund's average NAV in quarter $q$"),
                        (
                            r"A_{q-1} \times \frac{\overline{\mathrm{NAV}}_q}{\overline{\mathrm{NAV}}_{q-1}}",
                            "what last quarter's assets would be worth now from market moves alone",
                        ),
                    )
                ),
                Example(
                    "AUM rises from ₹1,000 crore to ₹1,150 crore while the average NAV rises 10%. Market moves "
                    "explain ₹1,100 crore, so net inflow is ₹50 crore, or 5% of last quarter's assets."
                ),
                Md(
                    "Built in `services/mf/flows.py`. Large inflows matter most in small caps, where size erodes "
                    "returns because stocks are hard to trade in bulk (Chen, Hong, Huang and Kubik 2004), and money "
                    "chasing past winners tends to arrive late (Frazzini and Lamont 2008)."
                ),
            ),
        ),
        Section(
            title="Category percentile ranks",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Within one sub-category, each measure becomes a 0 to 100 score: 100 is the best fund, 0 the worst."
                ),
                Eq(r"P_j = 100 \times \frac{\operatorname{rank}\left(x_j\right) - 1}{N_c - 1}"),
                Where(
                    (
                        (r"x_j", "the measure (for example information ratio) for fund $j$"),
                        (r"\operatorname{rank}(x_j)", "the fund's position when sorted from worst (1) to best"),
                        (r"N_c", "the number of funds in sub-category $c$"),
                        (r"P_j", "the percentile rank of fund $j$"),
                    )
                ),
                Example(
                    "Ranked 31st from the bottom of 41 funds: $100 \\times 30 / 40 = 75$, better than 75% of peers."
                ),
                Md(
                    "Where lower is better (fees, down capture) the measure is ranked with its sign flipped. "
                    "Peers are the **Direct plan, Growth option** version of each fund, so one fund is not counted four "
                    "times (Direct and Regular, Growth and Income Distribution cum Capital Withdrawal (IDCW)), and "
                    "IDCW NAVs, which drop at every payout, never distort a rank. Sub-category labels that mean the same "
                    "thing ('ELSS' and 'ELSS- Tax Saver Fund') are pooled, and groups with fewer than 5 funds get "
                    "no ranks."
                ),
            ),
        ),
        Section(
            title="Does performance persist? A quartile transition test",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Sort funds into quartiles (four equal groups) by their calendar-year excess return over the TRI. "
                    "Then check which quartile each lands in the following year, pooling all years:"
                ),
                Eq(r"\hat p_{ij} = \frac{n_{ij}}{\sum_{j} n_{ij}}"),
                Eq(
                    r"\chi^2 = \sum_{i,j} \frac{\left(n_{ij} - E_{ij}\right)^2}{E_{ij}}, \qquad "
                    r"E_{ij} = \frac{n_{i\cdot} \, n_{\cdot j}}{n}, \qquad \text{degrees of freedom} = 9"
                ),
                Where(
                    (
                        (r"i, \; j", "the quartile in one year and in the next (1 = top)"),
                        (r"n_{ij}", "the number of funds that moved from quartile $i$ to quartile $j$"),
                        (
                            r"\hat p_{ij}",
                            "the estimated chance that a quartile-$i$ fund lands in quartile $j$ next year",
                        ),
                        (
                            r"n_{i\cdot}, \; n_{\cdot j}",
                            "row and column totals: all funds starting in $i$, all ending in $j$",
                        ),
                        (r"E_{ij}", "the count expected if this year's quartile told you nothing about next year's"),
                        (
                            r"\chi^2",
                            "chi-squared: how far the observed table is from 'no persistence'; large means real persistence",
                        ),
                    )
                ),
                Example(
                    "Of 100 top-quartile funds, 25 would stay on top by chance. If 31 do, the chi-squared test says "
                    "whether 31 is meaningfully above 25 given the sample size."
                ),
                Md(
                    "Studies of Indian equity funds find weak short-run persistence at best and none at one year, so "
                    "the test runs on your own data per category rather than assuming either way."
                ),
            ),
        ),
        Section(
            title="Luck versus skill",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Test enough funds and some will look skilled by chance. If no fund in a category of $N$ had any "
                    "skill, about 2.5% would still show a t-statistic above 1.96:"
                ),
                Eq(
                    r"\mathbb{E}\left[ \text{number of funds with } t > 1.96 \;\middle|\; \text{no skill} \right] "
                    r"= N \times \left( 1 - \Phi(1.96) \right) \approx 0.025 \, N"
                ),
                Where(
                    (
                        (r"\mid", "'given that': the expectation assumes no fund has skill"),
                        (r"1 - \Phi(1.96)", "the chance a pure-luck fund shows $t$ above 1.96, about 2.5%"),
                    )
                ),
                Md(
                    "The category view will compare the observed count with that baseline and apply the "
                    "Benjamini-Hochberg **False Discovery Rate (FDR)** procedure (Barras, Scaillet and Wermers 2010):\n"
                    "1. sort the funds' p-values from smallest to largest, $p_{(1)} \\le \\dots \\le p_{(N)}$;\n"
                    "2. find the largest $k$ with $p_{(k)} \\le k q / N$, where $q$ is the tolerated share of false "
                    "discoveries (for example 10%);\n"
                    "3. flag the first $k$ funds as likely skilled."
                ),
                Example(
                    "In a category of 80 funds, chance alone produces about 2 with $t > 1.96$. If 3 show it, there is "
                    "little evidence of skill in that category; if 12 do, some of them are probably real."
                ),
            ),
        ),
        Section(
            title="The scorecard",
            status=Status.LIVE,
            blocks=(
                Md(
                    "Modelled on how institutional raters (Morningstar's People, Process, Parent and Price pillars) "
                    "combine evidence, restricted to what our data supports. Each pillar is a category percentile "
                    "from 0 to 100, and the weights can be changed:"
                ),
                Eq(
                    r"\text{Score} = 0.30 \times P_{\text{price}} + 0.40 \times P_{\text{process}} "
                    r"+ 0.20 \times P_{\text{reliability}} + 0.10 \times P_{\text{parent}}"
                ),
                Where(
                    (
                        (
                            r"P_{\text{price}}",
                            "percentile of the fee, lowest Total Expense Ratio (TER) scoring highest",
                        ),
                        (
                            r"P_{\text{process}}",
                            "percentile of the gross information ratio over 5 years (3 when younger)",
                        ),
                        (
                            r"P_{\text{reliability}}",
                            "average percentile of selection-alpha t-statistic, beat rate and (flipped) down capture",
                        ),
                        (
                            r"P_{\text{parent}}",
                            "percentile of the fund house's share of equity funds beating their TRI over 3 years",
                        ),
                    )
                ),
                Example(
                    "Price 80, Process 60, Reliability 50, Parent 40: score $= 0.3 \\times 80 + 0.4 \\times 60 + "
                    "0.2 \\times 50 + 0.1 \\times 40 = 24 + 24 + 10 + 4 = 62$."
                ),
                Diagram(SCORECARD, height=300),
                Md(
                    "- **Price** carries 30% because fees are the most reliable predictor of relative performance.\n"
                    "- No score under 3 years of history, and none for index funds, Exchange Traded Funds (ETFs) or "
                    "funds of funds: an information ratio means nothing for a fund built to track an index.\n"
                    "- If a fund lacks the reliability or parent pillar, the remaining weights are scaled up to sum "
                    "to 100%.\n"
                    "- Flags: closet indexing ($R^2_{\\text{style}} > 0.97$), oversized small and mid cap funds, and "
                    "benchmarks still on a price basis."
                ),
            ),
        ),
    ),
)

TABS: tuple[Tab, ...] = (_RETURNS, _RISK, _BENCHMARKS, _RISK_ADJUSTED, _STYLE, _PEERS)

ABBREVIATIONS: tuple[Abbreviation, ...] = (
    Abbreviation("AAUM", "Average Assets Under Management", "a fund's average size over a quarter, published by AMFI"),
    Abbreviation("AMC", "Asset Management Company", "the fund house that runs the scheme"),
    Abbreviation("AMFI", "Association of Mutual Funds in India", "industry body that publishes NAVs and AUM"),
    Abbreviation("AUM", "Assets Under Management", "the total money a fund manages"),
    Abbreviation("BSE", "Bombay Stock Exchange", "India's older stock exchange; its indices have no TRI in our data"),
    Abbreviation("CAGR", "Compound Annual Growth Rate", "the steady yearly growth rate equal to the actual growth"),
    Abbreviation("CAPM", "Capital Asset Pricing Model", "the model behind beta and alpha"),
    Abbreviation("DSR", "Deflated Sharpe Ratio", "a Sharpe ratio adjusted for having picked the best of many"),
    Abbreviation("ELSS", "Equity Linked Savings Scheme", "tax-saving equity funds with a 3-year lock-in"),
    Abbreviation("ETF", "Exchange Traded Fund", "a fund listed on the stock exchange, usually tracking an index"),
    Abbreviation("FDR", "False Discovery Rate", "the share of 'significant' results expected to be luck"),
    Abbreviation("IDCW", "Income Distribution cum Capital Withdrawal", "the payout option, formerly called dividend"),
    Abbreviation("IR", "Information Ratio", "excess return per unit of tracking error"),
    Abbreviation("MF", "Mutual Fund", "a pooled investment run by an AMC and priced daily by its NAV"),
    Abbreviation("NAV", "Net Asset Value", "the price of one unit of a fund"),
    Abbreviation("PSR", "Probabilistic Sharpe Ratio", "the probability that the true Sharpe ratio beats a threshold"),
    Abbreviation("SEBI", "Securities and Exchange Board of India", "the regulator; defines the fund sub-categories"),
    Abbreviation("SLSQP", "Sequential Least Squares Programming", "the numerical solver used for style analysis"),
    Abbreviation("SR", "Sharpe Ratio", "return above the risk-free rate per unit of volatility"),
    Abbreviation("TE", "Tracking Error", "the volatility of a fund's gap to its benchmark"),
    Abbreviation("TER", "Total Expense Ratio", "the fund's yearly fee as a share of assets"),
    Abbreviation("TRI", "Total Return Index", "an index that reinvests dividends"),
)

SYMBOLS: tuple[Symbol, ...] = (
    Symbol(r"r_t", "r sub t", "a return on day (or period) $t$"),
    Symbol(r"\bar x", "x bar", "the average of $x$"),
    Symbol(r"\hat x", "x hat", "an estimate of $x$ made from data"),
    Symbol(r"\sum", "capital sigma", "add up the terms"),
    Symbol(r"\prod", "capital pi", "multiply the terms"),
    Symbol(r"\sigma", "sigma", "standard deviation; $\\sigma^2$ is the variance"),
    Symbol(r"\alpha", "alpha", "return not explained by the benchmark or style"),
    Symbol(r"\beta", "beta", "sensitivity to the benchmark"),
    Symbol(r"R^2", "R squared", "share of variation explained, from 0 to 1"),
    Symbol(r"\Phi", "capital phi", "standard normal probability: z-score to probability"),
    Symbol(r"\mathbb{E}[\cdot]", "expectation", "the long-run average value"),
    Symbol(r"\mathbf{1}[\cdot]", "indicator", "1 if the statement is true, otherwise 0"),
    Symbol(r"\lvert U \rvert", "size of a set", "how many items the set $U$ contains"),
    Symbol(r"\min, \; \max", "minimum, maximum", "the smallest or largest value"),
    Symbol(r"\chi^2", "chi-squared", "a test of whether counts differ from what chance predicts"),
    Symbol(r"t", "t-statistic", "an estimate divided by its standard error; above about 2 is unlikely to be luck"),
)

INDEX: tuple[IndexRow, ...] = (
    IndexRow("Returns", "CAGR 1/3/5/10Y", "cagr_*", "daily NAV", "Screener", Status.LIVE, _RETURNS.title),
    IndexRow(
        "Returns", "Rolling CAGR min / median / max", "rolling_*", "daily NAV", "Screener", Status.LIVE, _RETURNS.title
    ),
    IndexRow(
        "Risk",
        "Volatility, downside volatility, max drawdown (1Y)",
        "vol_1y, downside_vol_1y, max_dd_1y",
        "daily",
        "Screener, Risk map",
        Status.LIVE,
        _RISK.title,
    ),
    IndexRow(
        "Risk",
        "Volatility, max drawdown (3Y)",
        "vol_3y, max_dd_3y",
        "daily, 756 days",
        "Screener: Screen, Compare",
        Status.LIVE,
        _RISK.title,
    ),
    IndexRow(
        "Benchmark",
        "TRI vs price basis",
        "benchmark_symbol, benchmark_basis",
        "index_tri",
        "Screener: Screen, Compare",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Benchmark",
        "Excess return, tracking error, information ratio",
        "excess_3y, excess_5y, te_3y, te_5y, ir_3y, ir_5y, gross_ir_3y, gross_ir_5y",
        "weekly",
        "Screener: Screen, Compare",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Benchmark",
        "Alpha, beta, R², tracking error (1Y)",
        "alpha_1y, beta_1y, r2_1y, tracking_error_1y",
        "daily, vs TRI",
        "Screener",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Benchmark",
        "Alpha, beta (3Y)",
        "alpha_3y, beta_3y",
        "daily, 756 days",
        "Screener: Screen, Compare",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Benchmark",
        "Up / down capture",
        "up_capture_3y, down_capture_3y",
        "monthly",
        "Screener: Screen, Compare",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Benchmark",
        "Rolling 1Y beat rate",
        "beat_rate_1y_windows",
        "daily, full history",
        "Screener: Screen, Compare",
        Status.LIVE,
        _BENCHMARKS.title,
    ),
    IndexRow(
        "Risk-adjusted",
        "Sharpe, Sortino (1Y)",
        "sharpe_1y, sortino_1y",
        "daily",
        "Screener, Risk map",
        Status.LIVE,
        _RISK_ADJUSTED.title,
    ),
    IndexRow(
        "Risk-adjusted",
        "Sharpe, Sortino (3Y)",
        "sharpe_3y, sortino_3y",
        "daily, 756 days",
        "Screener: Screen, Compare",
        Status.LIVE,
        _RISK_ADJUSTED.title,
    ),
    IndexRow(
        "Risk-adjusted",
        "Probabilistic Sharpe Ratio",
        "psr_3y",
        "weekly",
        "Screener: Screen, Compare",
        Status.LIVE,
        _RISK_ADJUSTED.title,
    ),
    IndexRow(
        "Risk-adjusted",
        "Deflated Sharpe for best-of-N",
        "expected_max_sharpe",
        "per category",
        "Category lens",
        Status.PLANNED,
        _RISK_ADJUSTED.title,
    ),
    IndexRow(
        "Style",
        "Factor style weights",
        "style_weights_3y",
        "weekly, 7 factors + cash",
        "Screener: Screen, Compare",
        Status.LIVE,
        _STYLE.title,
    ),
    IndexRow(
        "Style",
        "Selection alpha, t-statistic, R²",
        "style_alpha_3y, style_alpha_t_3y, style_r2_3y",
        "weekly",
        "Screener: Screen, Compare",
        Status.LIVE,
        _STYLE.title,
    ),
    IndexRow(
        "Flows",
        "Net flows, flow %",
        "flow_cr, flow_pct",
        "quarterly AMFI AUM",
        "Screener: Category lens, Compare",
        Status.LIVE,
        _PEERS.title,
    ),
    IndexRow(
        "Peers",
        "Category percentile ranks",
        "add_category_ranks",
        "Direct Growth peers",
        "Screener: Category lens",
        Status.LIVE,
        _PEERS.title,
    ),
    IndexRow(
        "Peers",
        "Quartile persistence test",
        "persistence_matrix",
        "calendar years",
        "Screener: Category lens",
        Status.LIVE,
        _PEERS.title,
    ),
    IndexRow(
        "Peers",
        "Luck vs skill count, FDR",
        "luck_vs_skill",
        "per category",
        "Screener: Category lens",
        Status.LIVE,
        _PEERS.title,
    ),
    IndexRow(
        "Peers",
        "Composite scorecard",
        "fund_scorecard",
        "category percentiles",
        "Screener: Screen tab",
        Status.LIVE,
        _PEERS.title,
    ),
    IndexRow(
        "Builder",
        "Blended portfolio: growth, drawdown, factor mix, crash behaviour, overlap",
        "build_portfolio",
        "weighted fund NAVs",
        "Screener: Builder tab",
        Status.LIVE,
        _PEERS.title,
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
