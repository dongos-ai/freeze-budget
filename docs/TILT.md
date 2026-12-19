# How sensitive is a loss budget to the placement distribution?

Local design dated 19 December 2026, before acquiring the new Bybit windows below. The [earlier result](RESERVE-RESULTS.md) motivated this test. Its uniform-prefix account constrains the average hypothetical start. An interview challenge already shows a concentrated schedule can be much worse. This follow-up asks how small a change in inclusion probabilities suffices to matter and whether protecting against it leaves useful regret savings. This record has no public timestamp.

## Data and order

Keep the June 2023 Bybit forest, July average blend, half-second clock, 30-minute scoring session, half-Brier, last live bundle, four consecutive misses and at least one live refresh between starts. Use the same acquisition, gap, coverage, validity and action construction as the [venue design](VENUES.md) and [first reserve study](RESERVE.md). Every approved start counts, including overlapping alternatives. Require all 3,597 starts and the 3,600 outcomes.

- **Primary** is the new forward window 1 October through 15 December 2026 inclusive (76 UTC dates). At least 60 eligible dates are required to make an empirical claim.
- **Transfer** is the previously unused gap from 1 April through 31 August 2025 inclusive (153 dates), between the earlier forward year and September pilot. At least 120 eligible dates are required. This is a temporal interpolation diagnostic and includes an archive depth change.

Keep successful and excluded dates in the coverage files. Analyze windows separately and do not replace a failed window. These dates can share market conditions with earlier work. No retuning, refitting on these windows, pooling windows, or picking another radius if this one fails.

## Model and tests

Let an outage scheduler place exactly nine stalls on a complete session. Given this tape, permit **any** probability law over legal schedules in which each possible start has inclusion probability at most 1.10 times 9/3597. This deliberately small, illustrative radius is unrelated to an estimate of live outages. Test expected excess loss per missed decision versus Average under the worst such law. Compare with a uniform-start average and unconstrained worst placement. For short prefixes, impose the stronger bound over every normalized nonnegative weight vector whose largest coordinate is at most 1.10 divided by prefix length. No assumption of independent placements. The guarantee concerns an expectation under this family, never an individual outage.

1. Use the original Average as the zero intervention. Compare the original shared Guarded, the unconstrained proposal, a constant mixture spending 25% on the proposal and a separate-label safeguard to the new shared safeguard.
2. Keep exactly the original delayed proposal, including 240 complete training starts, both geometric restrictions, simplex quantization and 16,385 candidate levels including zero. For a given complete start, write Δ for excess half-Brier versus the rounded baseline, averaged over the four ages. For the new rule use b = 0.000099 and clip Δ from below at −10b for the purpose of the account only. For each prefix enforce the 1.10 bound with target b for every as-yet-unseen outcome assignment. At start i, only labels through i−2 are known. Maximize the affordable level. The primary safeguard uses the same label for each target, the ablation allows each unsettled forecast to face its own worst label. Evaluate on actual **unclipped** losses versus the unrounded baseline. The margin covers baseline rounding.
3. Test the sharpness of the worst marginal calculation constructively. For a full session, convert the maximizing capped weights to a finite distribution on legal nine-stall schedules. Verify every inclusion and compare its expected excess with the calculated bound. Recheck prefix risks against actual realized losses at every date. Use exhaustive small examples and an independent integer checker of chosen levels and rejected successors on selected real prefixes.
4. Count dates on which Guarded exceeds 0.0001 at the full session under the 1.10 cap despite meeting the uniform limit. Show worst excess at multipliers 1, 1.01, 1.05, 1.10, 1.25 and 2. Give the corresponding frequencies for the new rule. Report both where it helps and how much it shrinks the proposal.

## Decision

Call the difference consequential only if Guarded breaches the 1.10 limit on at least 20% of eligible dates in **each** window and the new shared rule never breaches. Call the revised safeguard a material stress improvement only if its nine-stall regret saving over Average exceeds the earlier threshold of 0.005 at the lower end of the primary 95% interval, with a positive transfer mean. Also report damage at 1, 9 and 45 stalls with the original 0.0005 upper-end criterion. Do not recommend deployment if any check fails. The protection theorem itself is deterministic.

Use the same 10,000 paired circular calendar-block resamples as the venue study with its seed, 14 days primary, 7 and 28 as sensitivity. Report medians, signs, worst cases and month deletion. Compare the additional regret to Guarded. The earlier service clocks and execution results do not apply to this new rule. No inference about profits or live behavior.
