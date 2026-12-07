# An Independent Validation of the ERC Portfolio

*Héctor César Ornelas León*  
*November 2026*

---

## 1. Executive summary

I reviewed the Equal Risk Contribution portfolio of Maillard, Roncalli and Teïletche (2009) for one stated use: a long-only, unlevered, multi-asset allocation rebalanced monthly, with no expected-return inputs, across nine US-listed ETFs. I rebuilt the model from the paper, checked the implementation against the results it proves, compared it with four simpler alternatives, and ran it once on a holdout period, 2017 to 2025, that I had not looked at.

**Decision: fit for the stated use, with conditions.**

The implementation reproduces the paper, and the model does what it says at the moment it rebalances. The four findings that matter are these:

1. **The risk balance holds when the portfolio is rebalanced and not during the month that follows.** In 72% of holdout months the realized risk contributions were more unequal than estimation noise alone would explain.
2. **Estimating the correlations does not pay.** Inverse volatility, which ignores correlations, had a slightly higher Sharpe ratio than ERC at every cost level in the holdout, and the two portfolios differ by less than one percentage point of tracking error a year.
3. **The portfolio holds on average 46% in investment-grade bonds (IEF, TLT and LQD), between 32% and 60% depending on the month, and about 61% once high-yield credit (HYG) is included,** which leaves it exposed to rising rates. In 2022 it still fell less than a 60/40 portfolio, so my hypothesis that it would fall more was wrong.
4. **The choice of covariance estimator matters for costs.** An exponentially weighted estimator quadruples turnover.

The conditions are to use the convex formulation of the problem, to present the risk balance as an ex-ante property and not a guarantee, to monitor realized risk contributions and investment-grade bond exposure every month, and to keep inverse volatility as a standing challenger.

---

## 2. Scope and limitations

This is a first exercise in model validation by someone who has not worked in the field. I followed the validation structure of SR 11-7, the Federal Reserve's 2011 guidance on model risk management, which is conceptual soundness, process verification and outcomes analysis, at a reduced depth, and the report carries no regulatory authority. In April 2026 the federal banking agencies replaced SR 11-7 with SR 26-2, which is shorter and principles-based but keeps the same core of validation. I kept SR 11-7 as the working reference because it describes in more detail procedures this report relies on, such as benchmarking against simpler models and process verification, and Appendix F maps each section to both documents.

The plan was registered in `PROTOCOL.md` before any data was downloaded, and the analysis follows it. Every change I made is recorded in section 13 of the protocol with its date and its reason. The main one narrows the scope, so the sensitivity to the estimation window and the contributions to Expected Shortfall are left for future work.

The main limitations are these:

- **Independence is partial.** I implemented the model and I reviewed it. An AI assistant helped me write part of the code, and I reviewed it line by line.
- **The data is a proxy.** The paper's backtests use proprietary index data, so I do not reproduce their tables. My universe is similar to their global diversified example and it is not the same one.
- **The history is short.** Eighteen years, and the holdout depends heavily on 2018, 2020 and 2022.
- **Survivorship.** All nine funds still exist, and I chose them knowing that.
- **Costs are a flat rate,** which understates costs in the periods when spreads widen.

---

## 3. The model

The Equal Risk Contribution portfolio of Maillard, Roncalli and Teïletche (2009) chooses weights so that every asset contributes the same share of the portfolio's volatility. For weights $x$ and covariance matrix $\Sigma$, the volatility of the portfolio is $\sigma(x) = \sqrt{x^\top \Sigma x}$, and the contribution of asset $i$ is its weight times its marginal contribution to volatility,

$$
RC_i(x) = x_i \, \frac{\partial \sigma(x)}{\partial x_i} = \frac{x_i \, (\Sigma x)_i}{\sigma(x)}.
$$

These contributions add up to the total volatility of the portfolio, and the model sets all of them equal, so that $RC_i(x) = \sigma(x)/n$ for every asset.

The appeal of the model is that it uses only the covariance matrix and never estimates expected returns. Mean returns are far harder to estimate reliably than volatilities: in an earlier project (`quant-foundations-real-data`), estimating the mean return of the Mexican IPC within two percentage points required roughly 340 years of data, while volatility can be estimated reasonably well in months. Because mean-variance optimization is highly sensitive to errors in expected returns, risk-based rules like ERC drop them altogether and try to position themselves between equal weight, which ignores risk, and minimum variance, which tends to concentrate heavily in a few low-volatility assets.

Two special cases proved in the paper anchor how the model should be evaluated. With two assets (§3.1), the closed-form ERC weights are proportional to $1/\sigma_i$ and do not depend on the correlation at all. With $n$ assets and a constant correlation across all pairs (§3.2, eq. 3), the solution again collapses to inverse volatility, $x_i \propto 1/\sigma_i$. These results make inverse volatility the natural diagnostic benchmark: any difference between inverse volatility and ERC comes strictly from estimating the cross-asset correlations, which allows this validation to test whether estimating the full covariance matrix earns its keep.

The paper writes the problem in two ways. Equation (6) is a least-squares problem that minimizes the dispersion of the contributions,

$$
x^\star = \arg\min_{x} \sum_{i=1}^{n} \sum_{j=1}^{n} \big( x_i (\Sigma x)_i - x_j (\Sigma x)_j \big)^2 \quad \text{subject to} \quad \mathbf{1}^\top x = 1, \; 0 \le x \le 1, \tag{6}
$$

and it is not convex. Equation (7) is a log-barrier problem,

$$
y^\star = \arg\min_{y} \sqrt{y^\top \Sigma y} \quad \text{subject to} \quad \sum_{i=1}^{n} \ln y_i \ge c, \; y \ge 0, \tag{7}
$$

where $c$ is an arbitrary constant and the weights are $x^\star = y^\star / \mathbf{1}^\top y^\star$. It is convex, so it has a unique solution when the covariance matrix is positive definite. The authors prefer (6) for numerical convenience. I implemented both.

---

## 4. Process verification

I checked my implementation against the paper before using it. Every check is a unit test in `tests/test_erc.py`, and all of them pass.

| # | Check | Source | Result |
|---|---|---|---|
| 0 | Volatilities of 10, 20, 30 and 40% with constant correlation give 48, 24, 16 and 12% | §4.1 | Pass |
| 1 | Constant correlation gives inverse volatility | eq. (3) | Pass |
| 2 | Equal volatilities give weights proportional to the inverse of the weighted average correlation | eq. (4) | Pass |
| 3 | Weights are proportional to the inverse of beta | eq. (5) | Pass |
| 4 | Two assets: closed form, independent of the correlation | §3.1 | Pass |
| 5 | Minimum variance ≤ ERC ≤ equal weight, in volatility | Appendix A.3 | Pass at all 104 development and 108 holdout rebalances |
| 6 | Both solvers agree and contributions are equal | eqs. (6), (7) | See below |
| 7 | Scale and permutation invariance | definition | Pass |

**The non-convex formulation stops on the boundary.** On random covariance matrices, the least-squares solver of equation (6), started from equal weight, stops in about 4% of cases at a point where one weight is exactly zero and the other assets share the risk equally, and it reports success there. The barrier solver of equation (7) reaches equal contributions every time. The authors acknowledge on page 7 that they found examples where solving (6) numerically was tricky, and they suggest a relaxed version of the problem for the case where no solution is found. The behaviour I observed is harder to catch, because the solver does not fail, it returns a wrong answer and reports success. On the real covariance matrices of this universe, the SQP solver never stopped on the boundary in any of the 212 rebalances, 104 in development and 108 in the holdout. Under the rubric of the protocol this is a **Low** finding, valid in theory and immaterial at realistic parameters, and it goes to the appendix with the recommendation to use formulation (7).

**Data verification.** Because Stooq could not be queried reliably from a script, the daily total-return series were downloaded from Yahoo Finance (adjusted closes) and checked against returns published by iShares, State Street and Invesco, as recorded in section 13 of `PROTOCOL.md`. All nine funds traded on all 4,699 days, the automated quality checks in `src/data.py` flagged no observations, and every issuer comparison fell well within the one-percentage-point tolerance (Appendix A).

---

## 5. Conceptual soundness

**The covariance can be estimated well from one year of daily returns.** All the weights come from that matrix. In the development sample the sample and Ledoit-Wolf estimators give almost the same weights, with a median distance of 1.2% of the portfolio, so shrinkage barely matters with 252 observations and nine assets. EWMA with $\lambda = 0.94$ moves the weights by a median of 8.7% (about 9%) and turns over four times as much, 2.12 times the portfolio per year against 0.52, which raises the cost drag from 3.5 to 11.8 basis points a year. EWMA also had the highest development Sharpe ratio, 0.61 against 0.50, and as the protocol requires I report that and do not promote it to the holdout. Materiality: shrinkage is immaterial in this nine-asset setting, whereas the choice of a reactive estimator like EWMA is **Medium** because of its direct impact on turnover and trading costs.

**The covariance is stable between rebalances.** The model solves for equal risk contributions using the trailing 252-day covariance matrix, but the investor holds those weights over the month that follows. If volatilities or cross-asset correlations shift during the holding period, the realized risk contributions drift away from $1/n$. Section 7 tests this directly against a resampling noise floor and finds that the dispersion exceeds estimation noise in most months. Materiality: **Medium**, because it narrows the model's central claim from a holding-period property to an ex-ante property of the rebalancing date.

**Risk means volatility.** The model equalizes contributions to portfolio volatility, not to tail losses. It is worth separating two claims here. The Euler risk decomposition itself does not require returns to be normal; as Maillard, Roncalli and Teïletche (2009) note in section 1 (p. 3, footnote 1) and section 2.1 (p. 4, footnote 1), it only requires a risk measure that is homogeneous of degree one in the portfolio weights, which holds for volatility regardless of the return distribution and can also extend to measures such as Value-at-Risk under suitable hypotheses. The real limitation is practical rather than mathematical: under fat tails and asymmetric drawdowns, volatility is an incomplete measure of risk, and assets with heavier left tails, such as HYG, EEM or DBC, can drive a disproportionate share of crisis losses even when their variance contributions are equal. Testing contributions to Expected Shortfall (H5) is deferred to future work, so the empirical materiality of this assumption remains open.

**Low volatility assets receive large weights.** Because ERC penalizes both high volatility and high correlation with the rest of the portfolio, low-volatility fixed income dominates the capital allocation. In the development sample the portfolio holds on average 54% in investment-grade bonds (IEF, TLT and LQD), with a range of 40% to 66%, and 67% once high-yield credit is included. The weights are concentrated even though the risk contributions are equal by construction. The average Gini index of the ERC weights is 0.31 in development and 0.25 in the holdout, and the average Herfindahl index is 0.15 and 0.14, against 0.111 for nine equal weights (Appendix E). Figure 1 shows the weights over time. This concentration is the mechanism behind H4, which is about 2022. Materiality: **Medium**, because it creates structural interest-rate sensitivity that must be monitored.

![Figure 1. ERC weights at each rebalance, by asset class.](figures/fig1_erc_weights.png)

---

## 6. Benchmarking

All five strategies use the same universe, dates, monthly schedule, 252-day window and cost of 5 basis points per unit traded. The development backtest starts on 1 May 2008, when the first portfolio is built with a covariance estimated from the 252 trading days up to 30 April 2008, so the first year of data only serves as the first estimation window. The holdout starts on 3 January 2017, with a covariance estimated from 2016. Calmar ratios and the 1% one-day VaR are in Appendix E.

**Development sample, 2008 to 2016**

| Strategy | Return | Volatility | Sharpe | Max drawdown | Turnover / year | Cost drag (bp / year) |
|---|---|---|---|---|---|---|
| ERC | 3.6% | 6.9% | 0.50 | −18.7% | 0.52 | 3.5 |
| Inverse volatility | 3.7% | 7.6% | 0.48 | −21.9% | 0.44 | 3.1 |
| Equal weight | 3.4% | 11.0% | 0.33 | −31.2% | 0.37 | 2.7 |
| Minimum variance | 3.0% | 5.5% | 0.51 | −14.2% | 1.34 | 7.6 |
| 60/40 | 7.1% | 11.5% | 0.63 | −31.4% | 0.28 | 2.4 |

**Holdout, 2017 to 2025**

| Strategy | Return | Volatility | Sharpe | Max drawdown | Turnover / year | Cost drag (bp / year) |
|---|---|---|---|---|---|---|
| ERC | 5.2% | 7.3% | 0.41 | −19.3% | 0.47 | 3.3 |
| Inverse volatility | 5.6% | 7.5% | 0.44 | −19.7% | 0.41 | 3.0 |
| Equal weight | 7.2% | 8.8% | 0.56 | −19.1% | 0.27 | 2.4 |
| Minimum variance | 2.3% | 5.7% | 0.01 | −17.9% | 1.14 | 6.5 |
| 60/40 | 9.7% | 10.9% | 0.69 | −21.2% | 0.22 | 2.3 |

![Figure 2. Growth of one dollar in the holdout, net of costs, and the path of 2022.](figures/fig2_holdout_wealth.png)

The protocol splits the value of the model in two steps. The step from equal weight to inverse volatility is what knowing the volatilities is worth, and the step from inverse volatility to ERC is what knowing the correlations is worth. In the development sample the first step was large, with the Sharpe ratio rising from 0.33 to 0.48 and the drawdown falling from 31% to 22%, and the second step was small, from 0.48 to 0.50. In the holdout the first step reversed: equal weight had the highest Sharpe ratio of the three, 0.56, with about the same drawdown. The second step was again close to zero, and slightly negative. ERC and inverse volatility differ by 0.34 percentage points of return a year, with a tracking error of 0.93%, so they behave almost as one portfolio. Figure 2 shows the five paths.

Equal weight outperformed the risk-based rules in 2017 to 2025 because the highest-returning assets in that window were also among the most volatile. Over the nine-year holdout, gold (GLD, 15.4% annualized) and equities (SPY 15.0%, EFA 9.0%, EEM 7.5%) drove returns, while investment-grade bonds lagged sharply (IEF 1.3%, LQD 2.8%, and TLT −0.7% annualized). Equal weight resets to 33.3% in equities and 33.3% in investment-grade bonds every month, whereas ERC averaged 20.8% in equities and 46.0% in investment-grade bonds.

Minimum variance did the worst in the holdout, with a Sharpe ratio of 0.01, because concentrating in the least volatile assets meant concentrating in bonds during a period of rising rates. The 60/40 portfolio had the highest return and Sharpe ratio in both samples, and also the deepest drawdown in the holdout. Someone holding 60/40 would have given up return by switching to ERC, in exchange for a smaller drawdown in the stress years, which section 7 shows.

---

## 7. Outcomes analysis

![Figure 3. Realized Gini of the risk contributions in each holding period, against the noise floor.](figures/fig3_realized_balance.png)

**H1. The portfolio is balanced before the month and not after it.** At every rebalance the ex-ante contributions are equal by construction, with a Gini index of at most $1.4 \times 10^{-12}$. Recomputing them with the covariance actually realized over the following month gives a median Gini of 0.335 in the development sample. A covariance estimated from about 21 days is noisy on its own, so I compare that number with a noise floor, the Gini the same weights would show if the covariance had not changed, simulated by resampling the returns of the estimation window. The floor has a median of 0.224, and the realized Gini is above it in 82 of 104 months. The holdout confirms it with less force: the median realized Gini is 0.233 against a floor of 0.181, and it is above the floor in 78 of 108 months, or 72%. Figure 3 shows both series month by month. The imbalance depends a lot on the year. It was largest in 2019 and 2020, with medians of 0.42 and 0.37, and smallest in 2022 and 2023, with 0.17 and 0.14. In 29 development months and 20 holdout months some realized contribution was negative, which happens when an asset ended up hedging the rest of the portfolio. I set those contributions to zero before computing the Gini, so the index understates the imbalance in those months. H1 holds: the portfolio is balanced when it is built, and it does not stay balanced during the month, which means the model's central claim is a property of the rebalancing date and not of the holding period.

**H2. ERC does not beat inverse volatility after costs.** In the development sample the Sharpe ratios are 0.50 and 0.48. In the holdout ERC is slightly below inverse volatility at every cost rate:

| Cost per unit traded | ERC | Inverse volatility |
|---|---|---|
| 1 bp | 0.41 | 0.44 |
| 5 bp | 0.41 | 0.44 |
| 15 bp | 0.40 | 0.43 |

H2 holds. Nine years of data cannot separate two Sharpe ratios this close, so I do not read the difference as evidence that inverse volatility is better. What the result does show is that estimating the full covariance matrix bought nothing measurable over a rule that uses only the volatilities.

**H4. In 2022 ERC has a worse drawdown than 60/40.** This hypothesis was wrong. In 2022 ERC lost 13.3% with a maximum drawdown of 18.3%, and 60/40 lost 16.6% with a drawdown of 20.9%. I expected the large weight in bonds to hurt ERC more, since bonds and equities fell together that year. It did hurt, but ERC also held gold and commodities (averaging about 20% combined in 2022), where GLD was nearly flat (−0.8%) and DBC rose 19.3%, which 60/40 had nothing to offset. Every strategy reached its worst point of the holdout in October 2022.

**Sub-periods.**

| Year | ERC | Inverse volatility | Equal weight | Minimum variance | 60/40 |
|---|---|---|---|---|---|
| 2018, return | −2.6% | −3.3% | −5.7% | −0.3% | −2.0% |
| 2018, max drawdown | −6.0% | −6.5% | −10.1% | −2.9% | −10.6% |
| 2020, return | 7.1% | 9.3% | 12.7% | 2.1% | 16.6% |
| 2020, max drawdown | −14.7% | −16.3% | −18.0% | −11.0% | −18.7% |
| 2022, return | −13.3% | −13.7% | −12.5% | −14.1% | −16.6% |
| 2022, max drawdown | −18.3% | −18.9% | −18.4% | −17.1% | −20.9% |

In the three stress years ERC had smaller drawdowns than equal weight and 60/40, and in 2020 it gave up most of the recovery in exchange. That is the trade the model offers: less damage in a bad year and less gain in a good one.

---

## 8. Findings and use decision

Only High and Medium findings enter this table, as the protocol's rubric requires, and it is capped at seven rows.

| # | Finding | Severity | Evidence | Recommendation |
|---|---|---|---|---|
| 1 | The risk balance holds at the rebalancing date and not during the month. Realized contributions exceed the noise floor in 72% of holdout months. | Medium | §7, H1 | State the balance as an ex-ante property, and monitor realized risk contributions every month. |
| 2 | Estimating the correlations does not pay. Inverse volatility matched or beat ERC at every cost level, with a tracking error below 1%. | Medium | §6, §7, H2 | Keep inverse volatility as a standing challenger model, and justify ERC against it at each review. |
| 3 | The portfolio holds on average 46% in investment-grade bonds in the holdout (range 32% to 60%), and 61% including high-yield credit, so it is exposed to rising rates. In 2022 it still fell less than 60/40, so H4 was rejected. | Medium | §5, §7, H4 | Set a limit or a monitoring trigger on interest-rate exposure. |
| 4 | An exponentially weighted covariance quadruples turnover and cost drag, from 0.52 to 2.12 times the portfolio a year. | Medium | §5 | Use the sample or Ledoit-Wolf estimator, unless the extra cost is justified. |

**Decision.** The model is **fit for the stated use, with conditions.** The implementation is correct, the model does what it promises when it rebalances, and in the stress years of the holdout it lost less than equal weight and 60/40. None of the findings is High, because none of them changes the use decision. They do change how the model should be described and monitored. The conditions are:

1. Use the convex formulation of equation (7), which always reaches the solution.
2. Present the equal risk contribution as a property of the rebalancing date and not as a guarantee for the month.
3. Monitor every month the realized risk contributions and the portfolio's investment-grade bond (interest-rate) exposure.
4. Compare the model against inverse volatility at every review, since that simpler rule did as well.

Coming from data science and backtesting, my first instinct was to look for the configuration that performed best. Working through this project showed me that model validation asks a different question: whether a model delivers on its own stated claim for a specific use, and whether its extra complexity pays for itself against a simpler challenger. Here the mathematics held to machine precision, yet a simple inverse-volatility rule matched ERC at lower turnover, and the most useful part of the work was deciding what a user of the model would need to monitor, which is the kind of work I want to keep doing.

---

## Appendix

**A. Data checks.** I checked the downloaded series against figures published by three of the issuers. For TLT, the calendar-year market price returns that iShares publishes for 2021 to 2025 match mine within 0.05 percentage points. For SPY, State Street reports fiscal years ending in September at NAV, so I computed the same periods from my data, and the four years from 2022 to 2025 differ by at most 0.12 points. For DBC, Invesco publishes calendar-year returns only at NAV, and the gaps over ten years reach 0.4 points, which is what I would expect when comparing a closing-price series with the NAV of a futures-based fund. None of the gaps comes near the one-point threshold I set for reworking the download, so I kept the data as downloaded. The internal quality checks flagged no observations, and all nine funds traded on all 4,699 days.

**B. Low findings.**

- **The SQP solver can stop on the boundary.** On random covariance matrices it happens in about 4% of cases, and on the real matrices of this universe it never happened in 212 rebalances (section 4). Recommendation: use formulation (7).
- **Transaction costs are a flat rate.** This understates costs when spreads widen, but the effect on the conclusions is negligible: moving from 1 to 15 basis points changes the holdout Sharpe ratio of ERC by 0.01, and the ranking of the five strategies does not change.

**C. Deviations from the protocol.** See section 13 of `PROTOCOL.md`, which lists seven deviations with their dates and reasons. One of them, logged on 30 November, is a code defect I found after the holdout run, while building the figures: the last holding period of a backtest ran to the end of the data instead of the end of the backtest. It changed one row of the development results and none of the summary figures, and it could not affect the holdout, which ends where the data ends and was not run again.

**D. How to reproduce.** `pip install -r requirements.txt`, then `pytest`, then `python -m src.run development` and `python -m src.figures`. The holdout results are committed in `results/holdout/`, and the holdout script refuses to run twice.

**E. Supplementary metrics.** Calmar ratios and the 1% one-day historical VaR at the base cost of 5 basis points per unit traded:

| Strategy | Calmar (dev) | VaR 1% 1-day (dev) | Calmar (holdout) | VaR 1% 1-day (holdout) |
|---|---|---|---|---|
| ERC | 0.19 | 1.15% | 0.27 | 1.21% |
| Inverse volatility | 0.17 | 1.24% | 0.28 | 1.20% |
| Equal weight | 0.11 | 2.02% | 0.38 | 1.43% |
| Minimum variance | 0.21 | 0.89% | 0.13 | 1.08% |
| 60/40 | 0.22 | 2.24% | 0.46 | 2.01% |

*Turnover.* Turnover in this report is the sum of the absolute weight changes at each rebalance, which counts both the sales and the purchases that fund them, because that is the quantity the costs are charged on. The paper's turnover in Appendix A.4 divides the same sum by two, so its figures are half of mine for the same trades.

*Weight concentration (ERC).* Across the 104 development rebalances, the ERC target weights have a mean Gini index of 0.31 (median 0.32) and a mean raw Herfindahl index (sum of squared weights) of 0.15 (median 0.15). Across the 108 holdout rebalances, the mean Gini is 0.25 (median 0.25) and the mean raw Herfindahl is 0.14 (median 0.14), against a baseline of 0.111 ($1/9$) for nine equal weights. Note: unlike Maillard, Roncalli and Teïletche (2009), who compare weight and risk concentration across all strategies using a modified Herfindahl index rescaled to [0, 1] (Appendix A.4), this validation computes the raw Herfindahl and Gini indices only for ERC.

**F. Correspondence with SR 26-2.**

| Section of this report | SR 11-7 (2011) | SR 26-2 (2026) |
|---|---|---|
| 4. Process verification | Ongoing monitoring, process verification | Not a separate element |
| 5. Conceptual soundness | Conceptual soundness | Conceptual soundness |
| 6. Benchmarking | Ongoing monitoring, benchmarking | Not a separate element |
| 7. Outcomes analysis | Outcomes analysis | Outcomes analysis |
| 8. Conditions of use (monthly monitoring) | Ongoing monitoring | Ongoing monitoring |

## References

Maillard, S., Roncalli, T. and Teïletche, J. (2009). *On the properties of equally-weighted risk contributions portfolios.* Working paper, SSRN 1271972.

Board of Governors of the Federal Reserve System and Office of the Comptroller of the Currency (2011). *Supervisory Guidance on Model Risk Management.* SR 11-7 and OCC 2011-12.

Board of Governors of the Federal Reserve System, Federal Deposit Insurance Corporation and Office of the Comptroller of the Currency (2026). *Revised Guidance on Model Risk Management.* SR 26-2.

Ledoit, O. and Wolf, M. (2004). A well-conditioned estimator for large-dimensional covariance matrices. *Journal of Multivariate Analysis* 88(2), 365–411.

J.P. Morgan and Reuters (1996). *RiskMetrics Technical Document*, fourth edition.
