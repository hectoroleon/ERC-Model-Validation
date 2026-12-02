"""Figures for the report, built only from the committed results.

    python -m src.figures

Reads results/development/ and results/holdout/ and writes PNG files to
report/figures/. It does not rerun any backtest.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates
import matplotlib.pyplot as plt
import matplotlib.ticker
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUT = ROOT / "report" / "figures"

GROUPS = {
    "Equities (SPY, EFA, EEM)": ["SPY", "EFA", "EEM"],
    "Government bonds (IEF, TLT)": ["IEF", "TLT"],
    "Credit (LQD, HYG)": ["LQD", "HYG"],
    "Gold (GLD)": ["GLD"],
    "Commodities (DBC)": ["DBC"],
}
HOLDOUT_START = pd.Timestamp("2017-01-01")

plt.rcParams.update({
    "font.size": 9,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "figure.dpi": 150,
})


def read(sample: str, name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / sample / name, index_col=0, parse_dates=True)


def shade_holdout(ax, end) -> None:
    ax.axvspan(HOLDOUT_START, end, color="0.92", zorder=0)
    ax.text(HOLDOUT_START, ax.get_ylim()[1], "  holdout", va="top", ha="left", color="0.4")


def figure_realized_balance() -> None:
    claims = pd.concat([read("development", "erc_claims.csv"), read("holdout", "erc_claims.csv")])
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.plot(claims.index, claims["realized_gini"], lw=1.1, color="C0",
            label="Realized Gini of risk contributions")
    ax.plot(claims.index, claims["noise_floor_gini"], lw=1.1, color="C1", ls="--",
            label="Noise floor (no change in covariance)")
    ax.set_ylabel("Gini index")
    ax.set_ylim(0, None)
    shade_holdout(ax, claims.index.max())
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False)
    ax.set_title("H1. Risk contributions are equal at each rebalance (Gini = 0) and drift apart during the month",
                 fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig3_realized_balance.png")
    plt.close(fig)


def figure_weights() -> None:
    weights = pd.concat([read("development", "erc_weights.csv"), read("holdout", "erc_weights.csv")])
    grouped = pd.DataFrame({g: weights[t].sum(axis=1) for g, t in GROUPS.items()})
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.stackplot(grouped.index, grouped.T.to_numpy(), labels=grouped.columns, alpha=0.85)
    ax.set_ylim(0, 1)
    ax.set_ylabel("Weight")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.axvline(HOLDOUT_START, color="black", lw=1, ls="--")
    ax.text(HOLDOUT_START, 0.03, " holdout", va="bottom", ha="left", color="white")
    ax.legend(loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
    ax.set_title("ERC weights at each rebalance, by asset class", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig1_erc_weights.png")
    plt.close(fig)


def figure_wealth() -> None:
    returns = read("holdout", "daily_returns.csv")
    wealth = (1 + returns).cumprod()
    fig, axes = plt.subplots(1, 2, figsize=(7.5, 3), gridspec_kw={"width_ratios": [2, 1]})
    for col in wealth:
        lw = 1.8 if col == "ERC" else 1.0
        axes[0].plot(wealth.index, wealth[col], lw=lw, label=col)
    axes[0].set_ylabel("Growth of 1")
    axes[0].set_title("Holdout, 2017 to 2025, net of 5 bp costs", fontsize=9, loc="left")
    axes[0].legend(frameon=False, fontsize=8)

    y2022 = returns.loc["2022"]
    w2022 = (1 + y2022).cumprod()
    for col in ["ERC", "60/40", "Equal weight"]:
        lw = 1.8 if col == "ERC" else 1.0
        axes[1].plot(w2022.index, w2022[col] - 1, lw=lw, label=col)
    axes[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    axes[1].set_title("2022 (H4)", fontsize=9, loc="left")
    axes[1].legend(frameon=False, fontsize=8)
    axes[1].xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=[1, 4, 7, 10]))
    axes[1].xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b"))
    fig.tight_layout()
    fig.savefig(OUT / "fig2_holdout_wealth.png")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    figure_realized_balance()
    figure_weights()
    figure_wealth()
    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
