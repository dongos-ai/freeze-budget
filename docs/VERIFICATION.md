# Deribit study verification record

This record covers the [first study](../FIRST-STUDY.md) on Deribit. The date, timing, file count and test count below refer to that reconstruction only. The later Binance and Bybit experiments use different quotes and timing assumptions.

For the [current evidence checks](CHECKS.md), run `python -B -S verify_all.py` from the repository root with Python 3.10 or newer. It includes the original `verify.py`. Add `--exact` to check all recorded choices for [Ticket, delayed settlement and the hindsight ceiling](CHECKS.md#nine-stall-safety-and-the-hindsight-ceiling) and [the paired clocks](CHECKS.md#one-bin-earlier-with-a-common-benchmark). The [source replay](CHECKS.md#linux-setup-and-reconstruction) is separate.

## Reconstruction

The complete [reproduction script](../reproduce.sh) ran on 2026-12-19 in a new Python 3.12.3 environment under Ubuntu 24.04 in WSL2 on an AMD Ryzen 7 9800X3D. The C++20 programs were compiled with GCC 13.3.0. The dependencies were synchronized from [requirements.txt](../requirements.txt). The input cache initially contained only checksum-verified source archives for 57 BTC and 56 ETH dates. No fitted weights, features, model scores or inferred schedules were supplied to the rerun.

The run rebuilt the grids, forecasts, convex blends, stress tests, uncertainty estimates, deadline measurements and the second instrument. It took **7 min 53.21 s** with maximum process RSS **952,872 KiB**. All fourteen deterministic comparison files matched, including BTC and ETH daily results, training cuts, quality reports, the failed-date sensitivity, the main figure and the fixed-stage analysis. See [the machine-readable receipt](../results/reproduction.json). Its digests use LF newlines. Timing measurements vary by design.

| Check | Original | Clean reconstruction |
|---|---:|---:|
| Paired median solver speedup | 11.37× | 11.45× |
| Median full current availability, atomic | 7.84 µs | 7.70 µs |
| Median full current availability, current first | 1.96 µs | 1.92 µs |
| Largest discrepancy from scikit-learn | 4.44 × 10⁻¹⁶ | 4.44 × 10⁻¹⁶ |

The quoted times for the Deribit study assume locally cached inputs. A fresh download needs extra time. The timed solver is a scheduling primitive. The timed forecast kernel starts at a ready feature vector. Neither benchmark measures a live trading system.

## Fast independent checks

Run `python demo.py` to try the synthetic counterexample and reconstruct the daily comparison. With a compiled Linux build and NumPy, the demonstration also verifies a C++ schedule. Run `python verify.py` with just the standard library to reconcile the archived comparison, paired effects, leave-one-out ranges, training gaps, timing totals and all 36 deadline decompositions. Both portable commands were exercised under native Windows. Recomputing the original Deribit bootstrap intervals and schedules requires the pinned environment and data. The later [calendar checker](../verify_calendar.py) covers the BTC Envelope, Guarded and Tilted experiments.

At the time of the original study, `make test` ran 15 tests. The same suite passed a separate build with GCC undefined-behavior checks and standard library assertions via `python scripts/check_native.py`. The suite includes 560 generated small instances checked by enumeration, zero-cost ties, a forced negative marginal, schedule tampering, invalid inputs, receipt boundaries, data corruption, causal feature and pressure tests, LP bounds, gradient checks and deadline edge cases. The pricing path can return an explicit arithmetic-range error on pathological cost scales rather than proceed with an unsafe integer bound.

The real-tape pipeline checks the first hour of each input against an independent Python resampler, records the actual number of compared rows and validates all decompressed checksums. The BTC primary comparison checks the selected comparator's priced bound separately in Python. The raw quote records, placements and fitted parameters remain outside this repository. [Source and reuse terms](DATA.md)

The [offline viewer](../index.html) was exercised in Chromium with networking disabled, at widths of 320, 390, 820 and 1,380 pixels. Checks covered both assets, the BTC reversal, navigation between dates, invalid adjacent selections, greedy and optimal schedules, and the deadline slider. A local protocol digest verifies file content. It cannot independently attest to the date of the design.
