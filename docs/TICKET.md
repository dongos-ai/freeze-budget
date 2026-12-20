# What if an outage targets precisely the worst nine starts?

Local protocol recorded December 20, 2026. The [original expectation study](TILT-RESULTS.md), the breach curves and six [price ties](MIDPOINT.md) are already known. This is an additional question. It does not revise any earlier choice or threshold. No Bybit ETHUSDT archive has been examined in this project before this design. ETH on Deribit from the first project used different observations. No public registration is claimed.

## Objective

Keep the original four missed half-second forecasts per stall, three direction classes, last healthy bundle, proposal, Average weights and visibility delay. On any legal set of exactly nine starts in a session of 3,597 opportunities, require average excess half-Brier per missed forecast over Average to be at most **0.0001**. Starts must be separated by at least five. The schedule may be selected after seeing every realized loss. No independence or probability ceiling. A solution controlling only the expected loss does not answer this question.

Use the quantization and delayed information of the [Guarded design](RESERVE-METHOD.md). At each opportunity the publisher knows outcomes only through start minus two. Forecast all four ages. Evaluate the proposed policy on every start, even if it is never selected. Interpolate from rounded Average toward the rounded proposal on the same 16,385 levels. On a set of k starts define the debit as the **sum** of the four-age average excesses against the rounded baseline, in millionths. Protect every legal subset of size k from one to nine with cap

$$
891-(9-k)r .
$$

Compare reserves r of 0, **49** and 99. The middle choice reserves approximately half of each future allowance. Keep it primary even if an endpoint does better. The final allowance is 99 per start at nine, leaving room for rounding. Small sets can spend more than 99 per start when r is below 99. The policy must choose the largest affordable level under every continuation of the unknown labels. Test the implementation against a slow calculation of capacity and unaffordability of the next level. Compare with Average, Guarded and Tilted on identical inputs. These are distinct protections, with no claim that Guarded or Tilted were designed to meet the new constraint.

## Data

- **Development.** Use the original Bybit BTCUSDT dates of the Tilted forward panel with the integer-cent representation. These dates are known.
- **Transfer.** Use Bybit linear ETHUSDT. For each instrument fit the unaltered five forecast horizons in June 2023 and fit Average in July 2023. Use the original Bybit book depth, timestamp, high-water mark, grid, clock, label, exclusions and 98% eligibility rules of the [venue study](VENUES.md). Require at least 20 eligible sessions in each fit month. Require lossless integer cents for observed top prices. Use exact half-cent direction and movement as in the [cents replay](MIDPOINT.md). No price rescaling, cross-asset predictions or substitution of symbols.
- In each panel score all complete sessions from **October 1 to December 15, 2026**, inclusive. Require all 3,600 labels and all 3,597 starts. Record missing files, gaps, incomplete sessions and other exclusions. Require at least 60 dates for an empirical conclusion. Keep the instruments separate. They share dates, market conditions and infrastructure. Transfer concerns this pipeline on a different instrument, not an independent market regime.

## Comparisons

For each date record the largest realized excess over Average on a legal nine-stall schedule, the selected starts and the maximum regret against any of the three fixed experts on any such schedule. The regret adversary can choose its own expert and schedule. Optimize each comparison separately, using the unrounded Average as control. Report the number of dates above 0.0001. For the three new rules also report the average fraction of the proposal, the share of zero levels and the average fraction in the last 600 opportunities to expose exhaustion of credit. Preserve failed tests, repair technical errors and repeat the same conditions. Verify all schedules against the stored losses, and every new level against integer inputs.

The primary outcome is **ETH nine-stall regret saved** by the r=49 rule relative to Average, giving each eligible date equal weight. Call it a material improvement only with every exact check passed, full coverage requirements met and the lower endpoint of the 95% interval greater than 0.005. Also compare with r=99. Use the same paired 10,000 circular calendar block draws as the [earlier study](../scripts/venue_stats.py), seed 917030 and block length seven days. Include 14 and 28 as sensitivities. Report BTC results separately. No claim about actual outage frequency, execution or profit.

## Systems check

Measure the C++20 accounting update alone on the first, middle (index floor of count divided by two) and last eligible session of each instrument at all three floors. Replay each 20 times in a single thread with fresh state per session. Check all choices and charges before timing. Report state size, median, p99, clock overhead and a separate throughput pass. No claim about end-to-end latency or speed on another device.
