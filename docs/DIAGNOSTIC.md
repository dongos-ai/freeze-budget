# Why did a tighter simulated deadline appear to help?

This diagnostic was specified after seeing the first deadline curve and before analyzing losses for the individual boosting stages. On the twelve 2025 tapes the progressive policy at 1 µs scored a lower mean loss than waiting for all 75 iterations. That is an observation on this machine and workload. It may reflect different predictions at early stages, the association between compute time and example difficulty, or both.

Keep the current model, feature arrays, scoring population and captured per-day stage counts fixed. On each date compute the full fixed-stage loss at 10, 25, 50 and 75 iterations and for the already available trailing class rates. On the twelve calibration days in 2023 choose one stage from the four boosting depths by lowest mean daily loss, breaking ties toward fewer stages. Compare that choice with all four 2025 scores. This is retrospective.

For each deadline and day let p[j] be the measured fraction of rows served at stage j, including fallback. Let L[j] be the full daily loss if every row used j. Then M = sum p[j] L[j] is the **exact expected loss** if the observed multiset of release stages were assigned to uniformly permuted requests within this day. It holds the daily workload mix constant. It is a diagnostic counterfactual, not an implementable scheduler.

Break the gap to unlimited computation into two additive pieces. Negative numbers favor the timed rule.

- Composition = M − L[75]. How much is explained by using different forecast depths, ignoring their row assignments?
- Assignment = observed loss − M. How much is associated with timing and row characteristics beyond that mix?

Show each term for all deadlines and all days. Check that the full-stage loss matches the independently recorded bank, all stage counts sum to the complete daily population and the decomposition closes numerically. Interpret descriptively. Do not label post hoc choices as deployable, tune the main stress test or use these dates as an independent replication.
