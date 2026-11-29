"""Download and prepare the price data for the ERC validation.

Covers section 3 of PROTOCOL.md. It downloads daily total-return series for the
nine funds in the universe, pulls the risk-free rate, runs the quality checks
the protocol commits to, aligns the series on common trading days, and writes
data/prices.csv and data/rates.csv.

It also prints the total return of each fund, over the full sample and by
calendar year, so that the series can be checked by hand against the figures
the issuers publish for their own funds.

Run from the repository root:

    python -m src.data

Author: Ornelas Leon Hector Cesar
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

# ---------------------------------------------------------------------------
# Settings fixed by PROTOCOL.md
# ---------------------------------------------------------------------------

TICKERS = ["SPY", "EFA", "EEM", "IEF", "TLT", "LQD", "HYG", "GLD", "DBC"]

START = "2007-05-01"          # section 2: HYG launched 2007-04-04, plus one month
END = "2025-12-31"
END_EXCLUSIVE = "2026-01-01"  # yfinance treats `end` as exclusive

MAX_ABS_DAILY_RETURN = 0.25   # section 3, quality checks
MAX_GAP_TRADING_DAYS = 3

FRED_SERIES = "DFF"           # section 5: Fed funds effective rate
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}&cosd={}&coed={}"

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def rule(title: str) -> None:
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_prices() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (adjusted closes, volumes), one column per ticker, unaligned."""
    rule("DOWNLOAD")
    closes, volumes = {}, {}

    for ticker in TICKERS:
        raw = yf.download(
            ticker,
            start=START,
            end=END_EXCLUSIVE,
            auto_adjust=True,      # splits and distributions: total return
            progress=False,
        )

        if raw is None or len(raw) == 0:
            print("{:5}  FAILED, no rows returned".format(ticker))
            continue

        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)

        closes[ticker] = raw["Close"].astype(float)
        volumes[ticker] = raw["Volume"].astype(float)

        print("{:5}  {:5d} rows   {}  to  {}".format(
            ticker, len(raw), raw.index[0].date(), raw.index[-1].date()))

    if len(closes) != len(TICKERS):
        missing = sorted(set(TICKERS) - set(closes))
        sys.exit("Download incomplete, missing: {}".format(", ".join(missing)))

    return pd.DataFrame(closes), pd.DataFrame(volumes)


def download_rate() -> pd.Series | None:
    """Fed funds effective rate from FRED, as a daily decimal."""
    rule("RISK-FREE RATE")
    url = FRED_URL.format(FRED_SERIES, START, END)
    try:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        frame = pd.read_csv(io.StringIO(response.text))
    except Exception as exc:                      # noqa: BLE001
        print("FRED download failed:", type(exc).__name__, exc)
        print("The rate is only needed for Sharpe ratios, so this can wait.")
        return None

    date_col, value_col = frame.columns[0], frame.columns[1]
    frame[date_col] = pd.to_datetime(frame[date_col])
    series = (
        frame.set_index(date_col)[value_col]
        .apply(pd.to_numeric, errors="coerce")
        .dropna()
        .div(100.0)
    )
    series.name = FRED_SERIES
    print("{} rows   {}  to  {}   mean {:.2%}".format(
        len(series), series.index[0].date(), series.index[-1].date(),
        float(series.mean())))
    return series


# ---------------------------------------------------------------------------
# Quality checks, section 3 of the protocol
# ---------------------------------------------------------------------------

def quality_checks(closes: pd.DataFrame, volumes: pd.DataFrame) -> None:
    rule("QUALITY CHECKS")
    flagged = 0

    zero_volume = volumes.eq(0) | volumes.isna()
    if zero_volume.to_numpy().any():
        print("Days with zero or missing volume:")
        for ticker in TICKERS:
            dates = volumes.index[zero_volume[ticker]]
            if len(dates):
                flagged += len(dates)
                shown = ", ".join(str(d.date()) for d in dates[:8])
                more = "" if len(dates) <= 8 else " (+{} more)".format(len(dates) - 8)
                print("  {:5} {:4d}  {}{}".format(ticker, len(dates), shown, more))
    else:
        print("Zero or missing volume: none.")

    returns = closes.pct_change()
    extreme = returns.abs() > MAX_ABS_DAILY_RETURN
    if extreme.to_numpy().any():
        print()
        print("Daily returns beyond {:.0%}:".format(MAX_ABS_DAILY_RETURN))
        for ticker in TICKERS:
            dates = returns.index[extreme[ticker].fillna(False)]
            for date in dates:
                flagged += 1
                print("  {:5} {}  {:+.2%}".format(
                    ticker, date.date(), float(returns.loc[date, ticker])))
    else:
        print()
        print("Daily returns beyond {:.0%}: none.".format(MAX_ABS_DAILY_RETURN))

    print()
    print("Gaps longer than {} trading days:".format(MAX_GAP_TRADING_DAYS))
    any_gap = False
    for ticker in TICKERS:
        index = closes[ticker].dropna().index
        gaps = pd.Series(index).diff().dt.days
        long_gaps = gaps[gaps > MAX_GAP_TRADING_DAYS + 4]   # weekends and holidays
        for position, days in long_gaps.items():
            any_gap = True
            flagged += 1
            print("  {:5} {} -> {}  ({:.0f} calendar days)".format(
                ticker, index[position - 1].date(), index[position].date(), days))
    if not any_gap:
        print("  none.")

    print()
    print("Total flagged observations: {}".format(flagged))
    print("Each one is inspected and recorded, not dropped in silence.")


# ---------------------------------------------------------------------------
# Alignment, section 3 of the protocol
# ---------------------------------------------------------------------------

def align(closes: pd.DataFrame) -> pd.DataFrame:
    rule("ALIGNMENT")
    before = len(closes)
    aligned = closes.dropna(how="any")
    removed = before - len(aligned)

    print("Union of trading days:        {:5d}".format(before))
    print("Days where all nine traded:   {:5d}".format(len(aligned)))
    print("Removed:                      {:5d}  ({:.2%})".format(
        removed, removed / before if before else 0.0))

    if removed:
        incomplete = closes.index.difference(aligned.index)
        print()
        print("Which series were missing on the removed days:")
        counts = closes.loc[incomplete].isna().sum()
        for ticker in TICKERS:
            if counts[ticker]:
                print("  {:5} {:4d}".format(ticker, int(counts[ticker])))

    print()
    print("Final sample: {}  to  {}".format(
        aligned.index[0].date(), aligned.index[-1].date()))
    return aligned


# ---------------------------------------------------------------------------
# Figures for the issuer comparison, section 3 of the protocol
# ---------------------------------------------------------------------------

def issuer_comparison_table(aligned: pd.DataFrame) -> None:
    rule("TOTAL RETURNS, TO BE CHECKED AGAINST THE ISSUERS")
    print("Compare these against the figures each issuer publishes for its own")
    print("fund. State Street for SPY, BlackRock for EFA, EEM, IEF, TLT, LQD and")
    print("HYG, Invesco for DBC, and the trust for GLD.")
    print()

    full = aligned.iloc[-1] / aligned.iloc[0] - 1.0
    years = (aligned.index[-1] - aligned.index[0]).days / 365.25

    print("Full sample, {} to {} ({:.1f} years)".format(
        aligned.index[0].date(), aligned.index[-1].date(), years))
    print("  {:6} {:>12} {:>12}".format("fund", "cumulative", "annualized"))
    for ticker in TICKERS:
        total = float(full[ticker])
        annual = (1.0 + total) ** (1.0 / years) - 1.0
        print("  {:6} {:>11.2%} {:>11.2%}".format(ticker, total, annual))

    yearly = aligned.resample("YE").last()
    yearly = pd.concat([aligned.iloc[[0]], yearly]).pct_change().dropna(how="all")
    yearly.index = yearly.index.year

    print()
    print("By calendar year")
    header = "  year  " + " ".join("{:>8}".format(t) for t in TICKERS)
    print(header)
    for year, row in yearly.iterrows():
        cells = " ".join("{:>7.1%}".format(float(row[t])) for t in TICKERS)
        print("  {:<6}{}".format(year, cells))


# ---------------------------------------------------------------------------

def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    closes, volumes = download_prices()
    quality_checks(closes, volumes)
    aligned = align(closes)

    rate = download_rate()

    rule("WRITING FILES")
    prices_path = DATA_DIR / "prices.csv"
    aligned.to_csv(prices_path, float_format="%.6f")
    print("wrote {}  ({} rows, {} columns)".format(
        prices_path.name, len(aligned), aligned.shape[1]))

    if rate is not None:
        rates_path = DATA_DIR / "rates.csv"
        rate.reindex(aligned.index).ffill().to_frame().to_csv(
            rates_path, float_format="%.8f")
        print("wrote {}  ({} rows)".format(rates_path.name, len(aligned)))

    issuer_comparison_table(aligned)

    rule("DONE")
    print("These files are the official copy for the analysis. Commit them now,")
    print("so that the history shows the data entered after PROTOCOL.md.")


if __name__ == "__main__":
    main()
