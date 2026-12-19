# Freeze Budget · confirmatory plan v1

Written after development on the 2022 and 2023 samples and before retrieving the 2024–2026 sample files. This is a local freeze, with no external registration or timestamp guarantee.

## Decision

An inference service publishes a bundle every 500 ms. Which probability vector should a downstream process display during four consecutive missed publications? The service catches up completely before the next interruption. Only publication stalls are simulated. The recorded feed and state evolution continue. No claims about fills, P&L or the actual outage frequency of an exchange.

**Prediction.** Optimizing the average of daily worst regrets will improve worst regret over an average-loss optimizer by at least 0.005 half-Brier units per missed forecast, at a cost below 0.0005 under randomized stalls. These thresholds represent a design choice for this study. The strongest alternative is that a simple average is enough, or that a hindsight adversary picks unrepresentative schedules. Compare equal weights, the individual policies and a pressure trigger before recommending any use.

## Data and clocks

- Deribit BTC-PERPETUAL best quotes via Tardis.dev. First UTC day of each month only. Fit on 12 days in 2022, calibrate on 12 in 2023, test on all 33 from January 2024 through September 2026 inclusive. Test days stay separate until the analysis. No replacing difficult days. Abort and report if the source fails validation, has fewer than 160,000 quality-filtered decisions or fewer than ten moves either way in one day. Preserve any subsequent change as a dated amendment.
- At grid edge t, include messages with local receipt timestamp strictly less than t. Keep file order for ties. Predict the sign of the difference between last observed midpoints at t and t+500 ms. Targets do not overlap. Model features use current and trailing quotes only. The main tape uses last observation carried forward even across collection gaps, for a fixed clock. Check coverage after 60 seconds of warmup. If a day has no quote before its first required forecast, abort. For sensitivity, permit a stall only when its last healthy origin and all four missed decisions have 60 s of history and label endpoints with no snapshot older than 30 s.
- Grid indices are zero-based with t=(index+1)×500 ms. First stalled index 121 through 172795 inclusive. Each stall starts at s, misses s through s+3, with the last fresh bundle from s−1. Any two starts must differ by at least five slots. Exactly K=432 starts per day, or 1,728 missed decisions (1% of a full 24-hour grid). Other eligible decisions receive the fresh forecast. A warmup and final endpoint are reserved.

## Fixed competitors

The score is half the squared Euclidean distance to the down/flat/up one-hot outcome, bounded by one. Report the fresh 75-iteration gradient-boosted histogram classifier against a logistic imbalance model and a trailing 60-second rate. Train five fixed horizons on the same randomly selected 36,000 valid anchors per fit day, seed 820014. No tuning on test.

At each missed step, three fixed actions use the last good bundle. Carry the previous fresh prediction, use the smoothed trailing class frequencies, or use a directly trained age-matched forecast. Compare equal weighting, a per-age convex blend minimizing mean loss over potential calibration starts, and a per-age convex blend minimizing average daily worst regret. Use the same frozen experts for both optimizers. No future actor knows the outage placement or end time. The modeled scenarios always last four steps.

## Primary comparison

For each policy separately, maximize the mean loss on missed decisions minus that of the best single fixed action on the **same** schedule. The hindsight choice is one of the three actions for the entire day. Different policies may have different worst schedules. Round each stall's average regret to the nearest 10⁻⁷ for scheduling, then rescore without rounding. Keep a feasible witness and matching scalar-penalty upper bound. Recheck the primary schedules with a separate Python verifier. Fit the robust blend with cutting planes until the estimated training upper–lower gap is at most 0.00025 or 72 iterations. Report the gap.

For ordinary load, sample one uniformly distributed eligible start from each 400-step block, reserving one refresh at the boundary. Clip the first and last block to the legal range. Average 128 schedules per day, with NumPy seed YYYYMMDD. For pressure, use the first time the last good two-second message count exceeds the 99th percentile (higher interpolation) of up to 3,600 earlier grid values before the block. Force the last permitted start otherwise, including the first block if there is no history. All comparisons use matched phase and durations across policies within a schedule.

## Statistics

Day is the unit. Equal-weight the paired daily differences. Use 20,000 paired circular moving-block bootstrap replicates, length three sampled months, seed 334025. For support require **both** the 2.5th percentile of worst-regret improvement (average minus robust) greater than 0.005 **and** the 97.5th percentile of randomized loss cost (robust minus average) below 0.0005. Otherwise withhold the joint claim, even if the point estimate looks favorable. Report exact values and leave-one-day-out sensitivity. No automatic recommendation on mean loss. This interval is conditional on the observed series and approximate.

Secondary diagnostics include all policies, a single shared worst schedule, event gaps, worst absolute loss change versus fresh, K of 43 and 2,160, block lengths 1 and 6, time-ordered splits, and the pressure trigger. These are exploratory. No claims of superiority over all alternatives. Benchmark the exact solver against independent cardinality DP on the same tape. Wall times are measurements, separate from the simulated missing publications.
