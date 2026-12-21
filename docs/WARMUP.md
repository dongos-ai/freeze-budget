# Does the opening quote change the reversal?

**Why rerun.** The paired [clock comparison](LEAD-RESULTS.md) starts at grid slot 122, with 120 preceding positions at the early origin. On some dates the book had yet to publish at the first few grid positions. The [grid](../src/books.py) stores a zero book until the first update. A trailing direction count or a 120-bin difference can then include a spurious jump from zero. A training window needs valid observations throughout. The original calibration and evaluation, by design, retained all possible starts once the clock reached the cutoff.

The [BTC](../results/ticket/BTCUSDT/coverage_tilt.csv) and [ETH](../results/ticket/ETHUSDT/coverage_tilt.csv) reports put the latest first publication at 1,677 and 1,731 ms respectively. Grid bin $j$ includes messages **strictly before** $500(j+1)$ ms. Bin 3 always has an opening quote on these calendars. A complete early history requires $i-2-120\ge 3$, so use $i\ge125$. Reject a day if a later hole invalidates any required window.

## Fixed sensitivity on known data

Compare three calculations on both instruments and all 76 dates. Keep the original 30 June and 31 July 2023 splits, the 2026 evaluation dates, the prediction targets, nine-start spacing rule, expert definitions and reserve 49 fixed. Training already excludes invalid windows. Keep the classified directions and the ordinary and early forecast banks unchanged.

1. Reproduce the original comparison from the published tapes.
2. Remove starts 122 through 124 from the schedule search only. Keep the original delivered forecasts and original rolling history intact.
3. Use exactly 3,593 starts at grid slots 125 through 3717 for **both** July calibrations and every evaluation day. Re-estimate each blend independently, reset both rolling fits and both accounts at 125, and recompute all proposals and issued losses. Require valid feature history and observed labels from the earliest origin through the final scored class, and recheck all six expert loss series against their original suffixes.

In each calculation report paired regret relative to each side’s three experts and relative to all six, ties, daily reversals, and the mean loss difference across eligible starts. Check the loss limit against each clock’s own calibrated Average. This is a robustness check prompted by an inspection of a completed study. It cannot restore independent holdout status or replace the original Ticket decision.

## What changed

| Asset and comparison | Early mean loss lower | Mean loss change | Regret change, own three | Regret change, same six | Reversals |
|---|---:|---:|---:|---:|---:|
| BTC original | 67 | −0.0017952 | −0.109733 | +0.095896 | 76 |
| BTC remove starts only | 67 | −0.0017985 | −0.109658 | +0.095742 | 76 |
| BTC recalibrate and reset | 67 | −0.0018019 | −0.109691 | +0.095753 | 76 |
| ETH original | 13 | +0.0003301 | −0.113109 | +0.083894 | 75 |
| ETH remove starts only | 13 | +0.0003299 | −0.113025 | +0.083877 | 75 |
| ETH recalibrate and reset | 12 | +0.0003311 | −0.113087 | +0.083833 | 75 |

All changes are early minus ordinary, in half-Brier loss per missed forecast. Each row summarizes 76 dates. In all three calculations, early won on every date against each clock’s own three experts. With the same six experts it won only on ETH on November 8. There were no ties. The mean loss across starts has a different interpretation. Its sign changed on one ETH date after recalibration. On November 26 the mean change moved from −6.76 to +7.64 millionths.

On the original July fit, 62 BTC and 31 ETH starts per clock had incomplete histories. In evaluation the ordinary clock had 14 BTC and 75 ETH such starts. The early clock had 42 and 116 respectively. These are totals across dates. Both clocks now use all the same July starts, unlike the original ordinary fit that started at slot 121. At slot 125, the early origin is 123, its 120-bin price change begins at book 3, and its last 120 direction signs are those at bins 4 through 123. A [boundary test](../tests/test_lead_warmup.py) changes the sign at 3 and checks that all input rows from 123 onward remain identical.

For both recalibrated clocks, the maximum excess relative to their own unrounded Average was below 99.012 millionths over every legal set of nine stalls. The restriction of the old losses to fewer allowed schedules inherits the original bound. Neither calculation prices the unobserved time spent receiving packets.

## Verify

~~~sh
python -B -S verify_lead.py --exact
python -B -S verify_warmup.py --json
FULL=1 OFFLINE=1 bash lead.sh
~~~

The [offline reader](../verify_warmup.py) checks coverage counts and all six original expert loss series. For each date in [BTC](../results/lead/warmup/BTCUSDT/daily.csv) and [ETH](../results/lead/warmup/ETHUSDT/daily.csv), the compressed ledger contains ten ASCII date bytes followed by ordinary and early blocks. Each start stores an unsigned ten-byte little-endian issued-loss numerator over $8(10^7\cdot 16{,}384)^2$ and one little-endian binary64 Average loss. These suffice to recover every price. Equality of the unchanged expert losses, label identity and validity of the input windows are checked in the [source replay](../scripts/lead_warmup.py), which rebuilds the forecasts from the pinned prefixes. The final command requires the [prepared cache](CHECKS.md).
