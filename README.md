# An Independent Validation of the ERC Portfolio

*Héctor César Ornelas León*

This repository is an independent validation of a published portfolio model. The model is the **Equal Risk Contribution (ERC)** portfolio of Maillard, Roncalli and Teïletche (2009), a rule that chooses weights so that every asset contributes the same share of the portfolio's risk. I did not design the model and I am not defending it. I rebuilt it from the paper, tested the assumptions it rests on, compared it with simpler alternatives, ran it once on years I had not looked at, and wrote down what I found.

The deliverable is the report, [`report/validation-report.pdf`](report/validation-report.pdf). The code and the results are the evidence behind it.

## The result in short

**Fit for the stated use, with conditions.** The stated use is a long-only, unlevered, multi-asset allocation across nine US-listed ETFs, rebalanced monthly and with no expected-return inputs.

My implementation reproduces the paper, and the model does what it says at the moment it rebalances. The four findings that matter are these:

1. **The risk balance holds when the portfolio is rebalanced, and it fades during the month that follows.** In 72% of the holdout months, the realized risk contributions were more unequal than estimation noise alone would explain.
2. **Estimating the correlations does not pay.** Inverse volatility, which ignores correlations, had a slightly higher Sharpe ratio than ERC at every cost level in the holdout, and the two portfolios moved almost as one.
3. **The portfolio is heavy in bonds.** It held on average 46% in investment-grade bonds (IEF, TLT and LQD), and about 61% once high-yield credit is included, which leaves it exposed to rising rates. In 2022 it still fell less than a 60/40 portfolio, so my hypothesis that it would fall more was wrong.
4. **The covariance estimator matters for costs.** An exponentially weighted estimator quadruples turnover.

The conditions are to use the convex formulation of the problem, to present the risk balance as something that holds on the rebalancing date and not as a guarantee, to monitor realized risk contributions and bond exposure every month, and to keep inverse volatility as a standing challenger.

## A note before you start

I am not a model validator and I have not worked in the financial industry. I am a data scientist studying quantitative finance, and this project is how I am learning what that work involves. I wrote the report with the care I would want in a professional document, and it claims no authority beyond that. Where I am unsure about something, the report says so. Section 2 of the report lists the limitations of the validation itself, starting with the one that matters most: I both implemented the model and reviewed it, so the independence is partial.

I also used an AI assistant in this project, to help write and debug part of the code, to challenge my reasoning and to check that every number in the text matches what the code prints. I reviewed the code line by line. Working this way let me spend more time on the part I care about the most, which is deciding what to test and judging which problems actually matter. If you find a mistake, I would like to know.

## What model validation is

In US banking there is a function whose job is to challenge models that somebody else built. It checks whether the theory and the assumptions of a model hold up, whether the model was implemented correctly, and whether what it predicted resembles what actually happened. It ends with a decision about whether the model is fit for a stated use and under which conditions.

The Federal Reserve described this work in SR 11-7, issued in 2011, and that is the structure this report follows. In April 2026 the Fed, the OCC and the FDIC replaced it with SR 26-2, a shorter and more principles-based guidance that keeps the same core of validation. I kept SR 11-7 as the working reference because it describes in more detail two things this report relies on, comparing a model against simpler alternatives and verifying its implementation. Appendix F of the report shows where each section falls under both documents.

So the question here is not whether the ERC portfolio beats the market. The question is whether it does what its authors said it does, when it stops doing it, and what someone considering it would need to know first.

## Why this model

The ERC portfolio uses only the covariance matrix of returns, and it never estimates expected returns. In my other repository, [`quant-foundations-real-data`](https://github.com/hectoroleon/quant-foundations-real-data), Module 3 found that knowing the mean return of the IPC within two percentage points would need around 340 years of data, while a volatility can be estimated well in months. That asymmetry is the reason a whole family of portfolio rules avoids expected returns, and ERC is one of them, so it was the natural thing to look at next.

The same repository also gave me the question to ask. In Module 8, the minimum-variance portfolio estimated with 2005–2015 data promised a volatility of 7.8% and delivered 10.7% during 2016–2026, slightly more than putting the same amount in each asset. A portfolio built to have the lowest risk did not have the lowest risk, because the correlations it used had changed. ERC makes a similar kind of promise about risk, and this project asks whether that promise holds outside the window used to build the portfolio.

There was a practical reason too. The paper proves several closed-form results in its appendices and prints one numerical example that can be reproduced exactly, so the tests in `tests/` check my implementation against the mathematics instead of against my own expectations. A finding that comes out of broken code is worse than no finding, and this was the cheapest way to close that risk before criticizing anything.

## Rules I followed

- **The model is published and it is not mine.** I reimplemented it from the description in the paper and did not read or reuse any existing implementation.
- **The protocol came first.** [`PROTOCOL.md`](PROTOCOL.md) fixes the universe, the sample split, the costs, the hypotheses and the rubric used to grade findings. I committed it on November 1, 2026, before any data was downloaded, and its commit timestamp can be checked against those of the data and the results.
- **Every change is on the record.** I did not edit the protocol after registering it. Each change has a dated row in its section 13, with the reason. The most important one reduced the scope on November 27, also before any data existed.
- **The holdout was run once.** Everything exploratory happened in the development sample, 2007–2016. The 2017–2025 window was run a single time, with one configuration chosen in advance, and the output is committed in `results/holdout/` as it came out. The script refuses to run it again.
- **Materiality over completeness.** Many problems can be found in any model. The report ranks them, and only the ones that would change a decision reach the findings table.
- **The mathematics stays visible.** The analysis uses only numpy, pandas, scipy and matplotlib. The risk contributions, the two solvers and the concentration measures are written by hand.

## What is in the repository

| Path | Contents |
|---|---|
| `PROTOCOL.md` | The pre-analysis protocol, registered before any data was downloaded, with its deviations log |
| `report/` | The validation report as PDF and Markdown, its figures, and the script that builds the PDF |
| `data/` | The price and rate series the analysis runs on, committed so the numbers can be reproduced exactly |
| `results/` | The output of the development and holdout runs, as CSV files |
| `src/` | Data download, the two ERC solvers, covariance estimators, backtest, metrics, the runner and the figures |
| `tests/` | 38 unit tests, most of them checking results the paper proves |

## Data

Nine US-listed ETFs that stand in for the asset classes of the global diversified example in the paper: SPY, EFA, EEM, IEF, TLT, LQD, HYG, GLD and DBC. Daily total returns from May 2007 to December 2025, 4,699 common trading days, plus the Fed funds rate from FRED for the Sharpe ratios.

The protocol planned Stooq as the main source, but I could not query it reliably from a script, so I used Yahoo Finance adjusted prices instead (row 1 of section 13). To check them, I compared my returns with the figures that iShares, State Street and Invesco publish for their own funds, and every comparison fell within the tolerance I had set. The details are in Appendix A of the report.

The paper's own backtests use index data that is not public, so I cannot reproduce their tables and I do not present my results as a replication of them.

**One data detail worth knowing.** HYG started trading on April 4, 2007, so no sample that includes it can start earlier. I allowed one month after the launch before using its prices, and that is what sets the start date at May 2007.

## How to run it

```
git clone https://github.com/hectoroleon/ERC-Model-Validation.git
cd ERC-Model-Validation
python -m venv .venv
.venv\Scripts\activate          # Windows; on Mac or Linux: source .venv/bin/activate
pip install -r requirements.txt
pytest                          # 38 tests: the checks of section 10 of PROTOCOL.md and the backtest engine
python -m src.run development   # reruns the development sample into results/development/
python -m src.figures           # rebuilds the figures from the committed results
```

The data is already in `data/`, so `python -m src.data` is only needed to download it again, and a fresh download can differ in the last decimals. The holdout results are already in `results/holdout/`, and `python -m src.run holdout` refuses to overwrite them.

To rebuild the PDF of the report, `python report/build_pdf.py`. It needs `pip install markdown playwright` and `playwright install chromium`, which are not in `requirements.txt` because the analysis does not need them.

## Scope and limitations

What this repository is:

- An independent review of one published portfolio model, following the structure that model risk management uses in US banking, with the implementation checked against the mathematics before any conclusion is drawn.
- A record of which assumptions of the model hold with real data, which ones do not, and which of the failures actually matter.

What it is not:

- **It is not a trading strategy or investment advice.** No part of this project tries to beat the market, and the model under review does not try either.
- **It is not an institutional validation.** It carries no regulatory authority and does not claim any.
- **It is not a replication of the paper's results.** What I reproduce is the published numerical example and the results proved in the appendices.

Limitations:

- **Independence is partial.** The same person implemented the model and reviewed it.
- **The scope is reduced.** The sensitivity to the estimation window and the contributions to Expected Shortfall are left for future work.
- Eighteen years is a short history for anything that depends on rare events, and the holdout leans on 2018, 2020 and 2022.
- The nine funds all still exist today and I chose them knowing that. A fund that had closed would never have entered the list.
- Transaction costs are a flat rate, the same for every fund and every year, which understates what trading costs during a crisis.

## Sources

Maillard, S., Roncalli, T. and Teïletche, J. (2009). *On the properties of equally-weighted risk contributions portfolios.* Working paper, May 2009, SSRN 1271972. Published as *The Properties of Equally Weighted Risk Contribution Portfolios*, Journal of Portfolio Management 36(4), 60–70, 2010. I use the working paper because the journal version drops the appendices, and the appendices hold the proofs the tests rely on.

Board of Governors of the Federal Reserve System and Office of the Comptroller of the Currency (2011). *Supervisory Guidance on Model Risk Management.* SR 11-7 and OCC 2011-12.

Board of Governors of the Federal Reserve System, Federal Deposit Insurance Corporation and Office of the Comptroller of the Currency (2026). *Revised Guidance on Model Risk Management.* SR 26-2.

## Related work

[`quant-foundations-real-data`](https://github.com/hectoroleon/quant-foundations-real-data) rebuilds the material of MIT's 15.455x with real market data, from the point of view of someone who saves in Mexican pesos. It is where the groundwork for this project was done, and Modules 3 and 8 in particular lead directly into the questions asked here.

## About me

I am a Data Science and Engineering graduate from ITESO (2021–2025) and I work as a market intelligence and data analyst in Guadalajara, Mexico. I want to work in model validation, which means checking whether a model does what it claims before anyone relies on it. This repository is my attempt to do that work end to end on a model I did not build.

## License

MIT. See `LICENSE`.
