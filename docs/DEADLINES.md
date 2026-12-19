# Deadline experiment

Exploratory engineering extension, planned on 2026-12-19 after the main market results and before measuring per-decision service times. This reuses the 2025 BTC tapes. All outcomes in those tapes have already contributed to the main analysis. The time measurements will be new. This is a profiling exercise with no new claim of predictive generalization.

## Workload

Rebuild the five 75-iteration gradient-boosted classifiers from the unchanged 2022 sample. Compile their numeric tree nodes into a simple C++20 evaluator. Start the timer with the 28 features and trailing class rates already in memory. Use every scheduled decision between the warmup and final endpoint on all 12 first-of-month BTC dates in 2025, including flat periods and coverage gaps. Process one example at a time on one CPU thread, in chronological chunks. Randomize mode order within chunks using seed 1651. Warm each mode first.

1. **Atomic** computes all five horizons and then makes the complete bundle available.
2. **Current first** makes the current forecast available after 75 boosting iterations and computes the remaining horizons afterward.
3. **Progressive** also makes provisional probabilities available after iterations 10, 25 and 50. It continues to compute all 75 iterations and the other four horizons.

Compare all five final probability vectors to the recorded scikit-learn outputs on every row. Also compare all provisional stages against scikit-learn on an evenly spaced subset of at least 1,000 rows per date. Abort if any comparison differs by over 10⁻¹⁰. Time from a ready feature vector to an in-memory probability, including intermediate softmax and clock reads. Exclude model loading, quote ingestion, feature generation, network, marshalling and disk. Measure throughput with the same instrumentation. Record timing quantiles and per-chunk data, keeping individual prediction traces private.

## Scoring

At hypothetical deadlines of 0, 0.5, 1, 2, 3, 5, 8, 12, 20, 40, 80 and 500 microseconds, use the most advanced current forecast available on that request. If none has arrived, display the ready 60-second class rates. Also score the complete current classifier regardless of time. Charge half-Brier loss on every scheduled row. Report mean daily loss, fallback fraction, full current coverage and per-date results for each mode. The service finishes the rest of each bundle even after a timeout. This isolates access to the current prediction from the separate four-step outage study.

The test machines are general-purpose computers. Observed compute times change with hardware, cache and operating system load. Neither the deadlines nor the simulated release policies represent measurements from an exchange or production feed. Interpret the curve as descriptive. A loss at short budgets, a reversal or a negligible difference is a valid outcome.
