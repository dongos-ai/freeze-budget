# Reproduce Freeze Budget

From the repository root, use Python 3.10 or newer. Choose one command. Both check the archived evidence offline with the standard library. The second also checks every recorded choice in Ticket, the hindsight ceiling, delayed settlement and the original paired Lead experiment, and prints the individual reports.

~~~sh
python -B -S verify_all.py
python -B -S verify_all.py --exact --verbose
~~~

The default runs one check at a time. With spare CPU and memory, `python -B -S verify_all.py --exact --jobs 4` allows four concurrent checks. Each uses a separate Python process. Design records are checked first. Output stays in the same order, so long replays can delay later messages. The checks keep their own timers. Overlapping times cannot be added to measure the whole run. Some archive checks need a writable temporary directory.

Both check local design digests and exit nonzero on inconsistent evidence. A reproduced rejection counts as a successful check. Digests establish local file identity, without an independent timestamp. Even `--exact` starts from deposited forecasts or losses. For model fits or raw quotes, use the [Linux reconstruction](#linux-setup-and-reconstruction).

**For a short review**, try the [five-minute walkthrough](DEFENSE.md#five-minutes-under-cross-examination) and run the individual checks below. The [offline runner](../verify_all.py) includes the synthetic counterexample in `review/challenge.py`. The separate command `python review/challenge.py --check` tests the [owner exercise](../review/README.md) only after the owner implements it.

## Nine-stall safety and the hindsight ceiling

These commands read the same 76 Bybit sessions on each of ETHUSDT and BTCUSDT. ETH is the transfer test. BTC is a development comparison on the same dates. To run individual short checks, omit `--exact`.

| Command | Default check | With `--exact` |
|---|---|---|
| `python -B -S verify_ticket.py --exact` | Reprice worst excess and regret for six policies on every tape. Rebuild paired intervals, check the recorded timing counters and verify all three reserve paths on the first, middle and last dates per instrument. | Prove affordability and maximality for all 1,640,232 Ticket choices at reserves 0, 49 and 99. |
| `python -B -S verify_ceiling.py --exact --json` | Optimize Average on every tape. Check a legal schedule and a fixed expert per method and date to bound achievable saving from above. | Check all 1,640,232 cap and choice pairs, prove that the submitted schedules maximize regret on the supplied loss vectors and recheck online comparisons and calendar intervals. |
| `python -B -S verify_late.py --exact` | Reprice all four settlement paths, schedule maxima and changed levels on every date. Audit the account on the same three dates per instrument. | Check all 2,186,976 decisions against the labels available at issue time, including the permanently undisclosed case. |

**Read the signs.** Worst excess and expert regret have separate adversarial schedules. The safety budget allows 891 millionths of total excess over rounded Average across nine starts. The measured comparison with unrounded Average uses 100 millionths per miss. Regret saving subtracts the policy's worst regret from Average's worst regret. On [ETH at reserve 49](TICKET-RESULTS.md#paired-calendar-uncertainty), expect 74 positive dates out of 76 and a seven-day block 95% interval of [113.433, 135.403] millionths saved. Its lower endpoint fails the 5,000 requirement.

**Check the scale.** Use `python -B -S scripts/ticket_motion.py` to distinguish the mean interpolation level from the share of proposed probability movement actually taken. For ETH at reserve 49 these are 30.596% and 0.804%. Identical endpoints contribute no movement.

**Check the negative result.** In the [hindsight explorer](../ticket.html#ceiling), pick the highest bound. Even one adversarial schedule gives a lower bound on the selector's worst regret, hence an upper bound on saving. The [grid optima](CEILING-RESULTS.md) allow advance knowledge of the outcomes. The continuous bound relaxes the feasible interval and can be unattainable. Every daily upper bound falls below 5,000 millionths, so every resampled mean also falls short. The original ETH decision used the lower endpoint for mean saving. The impossibility result applies to the recorded forecast endpoints, one level across four ages and the same per-start constraint.

**Check the clock.** [Delayed settlement](LATE-RESULTS.md) keeps the proposed forecasts fixed, including the information they used. Only the account learns outcomes later or never. This tests a settlement assumption separately from feed latency. The [native example](../examples/late_settlement.cpp) shows why booking a provisional class as final can break the bound.

## One bin earlier, with a common benchmark

The [lead experiment](LEAD-RESULTS.md) moves the input cutoff for the entire forecast back 500 ms. Both clocks score the same 3,596 starts per date, grid indices 122 through 3717, after resetting both accounts and rolling fits. The original [timing design](LEAD.md) specified clock-specific regret and paired loss. The common expert comparison and loss decomposition are post hoc.

~~~sh
python -B -S verify_lead.py --exact
python -B -S verify_cross.py --json
python -B -S scripts/lead_bridge.py results --json
python -B -S scripts/lead_envelope.py results --json
python -B -S verify_warmup.py --json
~~~

1. [Verify the forecasts](../verify_lead.py) against the archived Ticket suffixes. Reconstruct issued probabilities, check each clock against its own Average and experts, then price the most favorable and unfavorable nine-start schedules for the difference between clocks. The default checks decision levels on three dates per instrument. `--exact` checks all **1,093,184** choices. The offline check reads the 912 future-input probe records. Repeating the perturbations requires the source grids.
2. [Check the witnesses](../verify_cross.py) for both issued paths against all six experts. The [generator](../scripts/lead_witness.py) solves backward. The checker independently solves forward, verifies spacing and integer prices on **1,824 schedules** and compares the maxima. One expert covers all nine starts. Maximize on each date before averaging. In `summary`, `own` assigns each clock its own three experts. `union` gives both paths the same six. Early has lower regret on 152 of 152 instrument-days under `own` and just one under `union`, ETH on November 8. The [explorer](../lead.html) shows the selected starts.
3. [Reconcile the loss changes](../scripts/lead_bridge.py) from the issued probabilities. The `overall` terms center all starts and ages within each date. Each age row centers separately. Average dates equally. Changes are early minus ordinary, with exact fractions in half-Brier units and decimals in millionths. A shared expert set still permits different maximizing schedules. The [whiteboard exercise](DEFENSE.md#could-a-shared-benchmark-explain-the-eth-gain) gives a check on the resulting gap.
4. [Bound the change under any shared benchmark](LEAD-BOUND.md), including ones outside the six recorded alternatives. The [independent maximizer](../scripts/lead_envelope.py) breaks schedule and expert ties to tighten both witness bounds. In the original paired experiment the own-clock difference fell below the outer bound on **29 BTC dates and 59 ETH dates**. These counts answer a different question from the 151 reversals under the six-expert union.
5. [Check the opening windows](WARMUP.md). Compare `original` with `remove_only` and `recalibrate`. The latter two use 3,593 starts, grid slots 125 through 3717. Only the last refits the blends and resets the accounts at 125. All three show 151 reversals. ETH dates with lower mean loss for Early fall from 13 to 12 after recalibration. The [reader](../verify_warmup.py) prices the archived losses against the six original expert suffixes. Reconstructing the new forecasts and checking the expert suffixes from source requires the full replay.

The instruments share dates and venue. The union includes forecasts using information unavailable at the early cutoff. This is a stress comparison on known losses. The 500 ms allowance uses exchange timestamps and leaves actual delivery time unmeasured.

## Exact cents and the October 14 trace

~~~sh
python -B -S verify_midpoint.py
python -B -S verify_features.py
python -B -S verify_sensitivity.py
python -B -S verify_roundoff.py
python -B -S verify_common.py --json
~~~

The [midpoint audit](MIDPOINT-RESULTS.md) checks six false direction labels on 1,483 retained venue-days. The feature audit also counts 31 unpaired sessions. It checks the archived binary32 change counts across all 1,514 usable grids. The sensitivity check restores the two comparison archives and reconciles provenance, calendars, score changes and decisions. *Directions* changes the class sequence and derived features. *Cents* also rebuilds spreads, midpoint differences and travel from integer prices.

On October 14 the label sequence stayed fixed. One four-bin midpoint change crossed two zero thresholds. The [trace verifier](../verify_roundoff.py) checks the deposited price pairs, leaf additions, probabilities and local trailing fit. It reconstructs integer proposals, checks every Guarded and Tilted level on both representations and matches all 14,388 recorded excesses. The public trace takes the split and leaf receipts as inputs. Rebuilding their provenance needs the cached quote grids and fitted forests.

The [common lottery](COMMON-RESULTS.md) uses that same date. The verifier proves an overrun minimum on each tape separately. Then it checks that one common lottery attains the smallest possible worst gap from those two minima. The weight used for the lower bound and the probability of mixing two actual lotteries serve different roles. The [explorer](../common.html) varies the latter.

## Fixed probabilities and weighted schedules

Run these checks in order for the complete 76-date interval. Each date has its own Tilted loss ranking and distribution of schedules. A ticket contains nine starts at least five positions apart. Every retained start has inclusion probability 9/3,270. All pricing uses the stored binary64 losses and the exact decimal threshold.

~~~sh
python -B -S verify_breach.py
python -B -S verify_fractional.py
python -B -S verify_sharp_four.py
python -B -S verify_reweight.py --json
~~~

1. [Breach pricing](BREACH-RESULTS.md) also runs the minimum-overrun audit. It checks both archives of 248,520 tickets, proves the optimum on every date for exactly 3,270 equally likely tickets and proves the unrestricted optimum on 68 dates.
2. The [first weighted search](FRACTIONAL-RESULTS.md) gives a strict improvement over equal tickets on the other eight dates. Its intervals describe that stage of the search.
3. The [October 4 certificate](SHARP-FOUR.md) closes one of those eight. The verifier checks 742 distinct schedules and proves a matching price bound over all legal schedules. Repeated copies are counted by integer multiplicity. Expanding the smallest possible equal-weight list would require 17,263,842,613,801,690,800 tickets.
4. [Reweighting](REWEIGHT-RESULTS.md) narrows the other seven intervals. The verifier checks each new lottery and recomputes the panel interval with equal weight per date. It rescores the October 4 lottery and uses the separate price proof above. The daily quantity `b` equals 3,270 times breach probability. Panel endpoints are probabilities and fields ending in `_pct` are outward-rounded percentages. In the [updated display](../frequency.html#updates), a smaller feasible value tightens the upper bound. Seven unrestricted minima remain open.

**Final result.** In the last report, `inherited` counts the 68 dates settled by the first proof and `sharp_four` supplies the 69th. Expect `improved` to equal seven. The mean minimum over arbitrary laws lies in **[0.320790123992%, 0.320790123994%]**. These are optimization bounds on the original recorded losses. They do not quantify sampling uncertainty about future outages.

### Exact numbers of equally likely rows

[Try a larger table](../resolution.html). The unit of width is 3,270 rows. For width $q$, every retained start must appear exactly $9q$ times. A repeated row is legal. The totals in the terminal give rows **per date**, and breaches across all 76 dates.

~~~sh
python -B -S verify_resolution.py
python -B -S verify_resolution.py --date 2026-10-31 --q 3 --write october31-q3.csv
~~~

The first verifies all 2,432 daily counts and strict records, including 34 new assignments. The second also writes a single table to a new file. On October 31 the multiplicities must sum to 9,810. Every retained start must occur 27 times. Check 38 breaches. At width two the smaller table needs only 25 in 6,540. Read [why joining shorter tables sometimes fails](RESOLUTION-RESULTS.md). Use `WORKERS=3 bash resolution.sh` to regenerate the assignments, the browser exhibit and the figure with offline inputs.

The same verifier also checks [which comparisons must recur](WIDTH-LIMIT.md). For a table with more than 17 quintillion rows, try `python -B -S verify_resolution.py --october-four 5279462573028041 --write exact-join.csv`. The CSV has 790 weighted schedules. For a case where the construction only gives an upper bound, replace the width with `1000000007` and choose another filename.

### Additional offline checks

| Question | Offline command | Evidence |
|---|---|---|
| What changes when the same starts are grouped differently? | `python -S scripts/joint_certificate.py` and `python -S verify_dependence.py` | Three exact November 8 lotteries and 780 comparisons |
| What are the overrun limits? | `python -S verify_lower.py` | The 76 Tilted minimum-overrun witnesses and prices |
| How does a frequency limit affect overrun? | `python -S verify_frontier.py` and `python -S scripts/frontier_ticket.py --budget 117/2` | All 1,133 segments on 20 selected dates and a November 8 example. Add `--csv example.csv` to the second command for a new output file. |
| Do nine permutations reconstruct the tickets? | `python -S scripts/permutation_gap.py` | Equal-ticket round trips on eight dates |
| What if starts are up to 1% more likely? | `python -S scripts/check_one_percent.py` | Exact offset counts and prices on two midpoint dates |
| Which comparisons survive a common timing law? | `python -S verify_placement.py` | Four probability bands on 195 dates |
| What changed with a different opening rule? | `python -S verify_opening.py` | 153 calendar records and 27 additional dates |
| Do the original paired intervals reproduce? | `python -S verify_calendar.py` | Seven BTC calendar views using an independent sampler with 7-, 14- and 28-day blocks |
| Can a prefix bound hide concentrated damage? | `python -S review/challenge.py` | Constructed probabilities and exhaustive pairs |

## Guarded, the adaptive fallback

```sh
python -S verify_reserve.py
python -S verify_reserve.py --json
python -S -m unittest discover -s tests -p test_verify_reserve.py
python -S -m unittest discover -s tests -p test_reserve_view.py
```

The [portable verifier](../verify_reserve.py) pairs all 12 policies on all 365 dates from October 2025 through September 2026. It rebuilds means and signed contrasts from [4,380 daily rows](../results/reserve/reserve_days.csv) and checks the saved [decision flags](../results/reserve/reserve.json). Positive regret savings favor Guarded. Positive damage and uniform-loss increases favor Average. The maximum observed extra mean loss across all prefixes was **0.0000990082**. The lower regret endpoint clears 0.005 and the upper damage endpoint at 45 stalls exceeds 0.0005.

### What gets checked with integers

The [first, middle and last dates](../results/reserve/certificates/) supply quantized baseline and proposal probabilities, class labels and chosen levels. The verifier reconstructs **10,791** decisions from these inputs and checks each [published path](../results/reserve/reserve_paths.csv).

1. Before start `i`, settle the outcome at `i − 2` if available. Combine overlapping forecasts of each pending slot before taking its worst class.
2. Check the accepted fraction exactly. If the step is below 16,384, try the next integer and require it to exceed the available credit. [Convexity and feasibility of zero](RESERVE-METHOD.md) rule out every higher step.
3. Recompute realized squared distances with the eventual labels. The reference in the daily results is unrounded. The permitted discrepancy is 3.01 × 10⁻⁷ per start.

### How to check the other 362 dates

The offline command aligns the [input manifest](../results/venues/inputs_reserve.csv), [coverage records](../results/venues/coverage_reserve.csv) and [verification ledger](../results/reserve/verification.csv) by UTC date. All 365 dates qualified. Each had at least 3,528 valid decisions out of 3,600, meeting the 98% screen. For each date the ledger must show 3,597 accepted starts, one rejected successor for each step below the full proposal and the same maximum prefix excess as the daily Guarded row. This reconciles **1,312,905** accepted steps and **1,095,843** rejected successors. The other 217,062 decisions already took the full proposal.

These are checks on recorded counts and input identifiers. The offline command recomputes integer decisions only on the three dates with certificates. Use `FULL=1 bash venues.sh` for the [all-date integer replay](../scripts/certify_reserve.py) from source inputs. The original experiment separately checked four protected variants on 12 evenly spaced dates.

The three portable certificates cannot establish how the forecasts or labels were generated. They also cannot guarantee outcomes on a selected subset of starts. Run `python -B -S review/challenge.py` to see two legal stalls cost 396 times the per-start credit even though every prefix stays within budget.

## Envelope, the two-venue test

```sh
python -S verify_venues.py
python -S verify_venues.py --date 2024-03-06
python -S verify_venues.py --json
python -S -m unittest discover -s tests -p test_verify_venues.py
python -S -m unittest discover -s tests -p test_venue_view.py
```

The first venue command prints the paired and later effects, the worst dates, the failed limits and the timing benefit. The second shows the largest paired regret loss for Envelope. Each row gives the policy, comparator, integer equation and nine start indices. Index zero means 00:01:01 UTC. Each step advances 500 ms. The JSON receipt includes venue-level results and the ranges after dropping a date or month.

### What the venue checker verifies

1. **Check who counted.** The verifier builds scheduled calendars for all four splits, checks archive identifiers and the 98% coverage screen, and intersects accepted dates before averaging venue results. The command requires 213 paired dates and 365 later Bybit dates. It checks all 5,754 nine-stall rows, including 31 extra Bybit sessions that never enter the paired estimator.
2. **Check the signs.** It rebuilds policy means, paired gains, fractions, both signs, extremes and ranges after removing one date or one month. Regret saved and timing savings use Average minus Envelope. Additional damage and uniform loss reverse that subtraction. The verifier reapplies the [decision rules](VENUES.md) using the saved interval endpoints.
3. **Check schedules and costs.** The selected starts must fit, respect spacing and satisfy the integer score equation. The command checks the fixed expert's price bound on all 72 [flow comparisons](FLOW.md) and confirms that 22 of 24 nine-stall objectives fell under the extra caps. Repricing the same marked quotes must obey the fee and slippage identities. The immediate alternative must agree across policies.
4. **Check the measured delivery.** The verifier reads the raw wall-clock and accelerated packet offsets from the two compressed archives. It checks deadline inclusivity, skipped packets, arrival order, runs, tail counts and timing percentiles. It matches July counts to every test date by venue and day of month and verifies equal healthy-slot losses across policies.

### Where the portable audit stops

The local digests check the protocol and two frozen fits. They cannot establish when the files were created. The venue verifier checks summary arithmetic and interval ranges. Run `python -S verify_calendar.py` to repeat the bootstrap from daily values. Rebuilding quotes, features, predictions, marks and integer objectives requires the source replay. The [full report](VENUE-REPORT.md) and [solver argument](METHOD.md) explain which conclusions require those inputs.

## Linux setup and reconstruction

The tested toolchain uses Ubuntu 24.04 under WSL2, Python 3.12.3, GCC 13.3 with C++20, GNU Make, Bash, gzip and uv. The replay also uses GNU coreutils (`cut`, `realpath`, `sha256sum`) and diffutils (`cmp`). Install the pinned Python dependencies once. Use LF line endings so the digests and byte comparisons match.

```bash
uv venv --python 3.12 .venv
uv pip sync --python .venv/bin/python requirements.txt
source .venv/bin/activate
make test
python scripts/check_native.py
bash venues.sh
```

The [native check](../scripts/check_native.py) builds and tests a temporary copy with undefined-behavior sanitization, float-cast checks and libstdc++ assertions. It clears `PYTHONPATH` for the child build so imports cannot fall back to a checkout listed there. The active environment and normal build stay intact.

The default [reconstruction](../venues.sh) uses no network after setup. It checks both design digests and the July fits, rebuilds statistical comparisons from the saved daily rows, recalculates delivery summaries from raw clocks and regenerates both exhibits. The [calendar bootstrap](../scripts/venue_stats.py) uses 10,000 circular resamples at 7, 14 and 28 days. Missing dates have zero weight. The script compares the regenerated summaries, figures and HTML against the archived versions and stops on discrepancies. Success ends with `Reconciled the paired, later and prefix studies.`

### Replay the market inputs

Choose one of the following commands after setup. A new cache requires network access to Binance and Bybit. The [archive reader](../src/archives.py) requests byte ranges through the first observation at or beyond 00:31:01 UTC. It checks the uncompressed session prefixes against six input manifests in [results/venues](../results/venues/). One of 1,350 scheduled venue-date records is marked missing. The 1,349 inputs include dates later excluded by quality checks.

```bash
# Fetch any missing inputs and rebuild.
FULL=1 bash venues.sh

# Rebuild exclusively from a complete existing cache.
FULL=1 OFFLINE=1 bash venues.sh
```

The full route rebuilds quote grids, trains the models, fits blend weights, solves and checks the stress schedules, scores the policies and repeats the all-date integer verification. It also compares daily rows, recorded trajectories and decompressed sample certificates. To preserve the original outage placements, both routes use the archived packet clocks. Set `FULL=1 RETIME=1` for a separate host-specific measurement and rescore in `rerun/retimed/`.

| Variable | Default | Effect |
|---|---|---|
| `FREEZE_CACHE` | `cache/` | Source archive prefixes, derived grids and models |
| `FREEZE_OUT` | `rerun/` | Rebuilt files, separate from the checked-in `results/` |
| `WORKERS` | `2` | One to four processes for quote preparation |

**Measured replay.** Two full checks from 1,349 cached source inputs completed in **14 min 31.72 s** and **14 min 35.57 s**. GNU `time -v` around the shell reported maximum resident set sizes of **225,028 KiB** and **239,008 KiB**. These are process high-water marks. Concurrent processes can require more memory in aggregate. Downloads and live retiming add work. Floating-point, library and compiler differences can affect exact comparisons on another host.

For the earlier Deribit study, use [its original setup](../FIRST-STUDY.md) and [verification record](VERIFICATION.md). Its `reproduce.sh` handles separate inputs and experiments.

## Streaming and placement checks

`make test-reserve` exercises the [sequential C++ interface](RESERVE-API.md) against 10,791 archived calls. The [placement experiment](TILT-METHOD.md) adds two separate calendars and a different probability model.

~~~sh
python -S verify_tilt.py
bash tilt.sh
bash reweight.sh
~~~

The first command checks both calendars and the archived midpoint paths. The [Tilted replay](../tilt.sh) rebuilds the daily comparisons, interval estimates, the [placement explorer](../tilt.html), [grouping experiment](../dependence.html) and [frequency explorer](../frequency.html). It compares the original overrun, frequency, fractional and frontier certificates after decompression. The [reweighting replay](../reweight.sh) uses the pinned environment and offline inputs from `results/` to regenerate both later packets, check their prices and compare the decompressed records.

To reproduce October 4 alone, solve the exact weights and prices from the 81 candidate schedules found during the search. Then run the independent checker on the new file.

~~~sh
python -B -m scripts.sharp_four results rebuilt-four.json.gz
python -B -S verify_sharp_four.py --packet rebuilt-four.json.gz
~~~

To reconstruct the 229 additional Bybit windows from source, run `FULL=1 bash tilt.sh`. The training and calibration months are the same June and July used by the venue study. The full run compares the signed loss arrays element by element before repricing. Add `OFFLINE=1` to require a complete cache.

The [opening audit](../verify_opening.py) matches 34 [exclusions](../results/tilt/exclusions.csv) to the [coverage records](../results/tilt/coverage_bridge.csv), including the June gap and August late start. The portable check reconciles the 32 early offsets with the [sensitivity ledger](../results/opening/calendar.csv). The full run reconstructs those openings separately. The alternative rule admits 27 additional dates. The original decision still uses 119 eligible dates, one below its minimum.

## Rebuild the integer-price and schedule experiments

After [Linux setup](#linux-setup-and-reconstruction), the default commands use deposited inputs and require no network.

~~~sh
bash midpoint.sh
bash ticket.sh
bash late.sh
bash lead.sh
~~~

- [Midpoint](../midpoint.sh) restores both price comparisons, recomputes the calendar summaries and gates, checks the October 14 mechanism, regenerates the common lottery and compares [the two-price explorer](../common.html).
- [Ticket](../ticket.sh) reprices the saved daily tapes, checks the native stream against the recorded choices, repeats the exact audit and recomputes paired intervals. It regenerates the hindsight levels and schedules, checks them with `verify_ceiling.py --exact` and compares [ticket.html](../ticket.html), including the [ceiling view](../ticket.html#ceiling). To rebuild only this viewer, use `python -B -S scripts/ticket_view.py results rebuilt-ticket.html`.
- [Late](../late.sh) replays all four settlement rules in C++ at reserve 49 and compares the stored levels and daily rows. An independent Python recurrence checks each decision. The forecasts stay fixed throughout.
- [Lead](../lead.sh) checks every original paired decision, regenerates the expert schedules and compares the decompressed [witnesses](../results/lead/schedules.json.gz). It repeats the loss decomposition, rebuilds the [benchmark figure](../results/lead/benchmark.svg), checks the warm-up sensitivity and independently verifies the schedules when rebuilding [lead.html](../lead.html). To produce the schedules alone, run `python -B -m scripts.lead_witness results rebuilt-schedules.json.gz` with a fresh output name.

### Start from source quotes

Populate the BTC cache with the full venue and Tilted commands above before the midpoint run. Midpoint always uses existing inputs. Full Ticket and Lead runs can fetch missing prefixes, including Bybit ETH. Set `OFFLINE=1` on both to require cached inputs.

~~~sh
FULL=1 OFFLINE=1 bash midpoint.sh
FULL=1 bash ticket.sh
FULL=1 OFFLINE=1 bash lead.sh
~~~

Use the same `FREEZE_CACHE` across these runs by default. If Tilted used a different `FREEZE_CACHE`, pass that location as `TILT_CACHE` to Midpoint, Ticket and Lead. `ETH_CACHE` can separately locate the ETH training, calibration and test prefixes for Ticket and Lead. Both overrides default to `FREEZE_CACHE`.

The full midpoint run re-decodes the source grids and retrains each representation. It rebuilds the label and feature ledgers, confirms identical exported forests on the traced comparison and checks the [roundoff witness](../results/midpoint/roundoff.json.gz) byte for byte after decompression. The full Ticket run fits BTC and ETH separately using the integer-cent inputs and recreates every forecast tape. The previous archived service clocks remain fixed.

The full Lead run refits both five-model banks per instrument, retains the original July weights for the ordinary path and calibrates the early blend on the paired starts. It repeats the future-grid changes, checks the ordinary controls against Ticket and compares both new paths with the archived receipts. It also refits the two blends on the 3,593 complete-history starts and tests the reissued losses and six expert series on that suffix.

### Inspect the binary files

For each instrument and date, [Ticket](../results/ticket/) stores 3,597 four-age bundles. The five columns of `levels` are Guarded, Tilted and Ticket reserves 0, 49 and 99. The four `controls` columns contain unrounded Average, Carry, Rate and Ahead losses. Both additional streams below use little-endian unsigned 16-bit integers in chronological date order. The checkers reject truncated or trailing data.

| Stream | Per date |
|---|---|
| `results/ceiling/<symbol>/levels.u16.gz` | For each start, a cap and chosen level for each of reserves 0, 49 and 99, in that order |
| `results/late/<symbol>/levels.u16.gz` | Three full 3,597-level vectors for One, Four and Blind. Original is the fourth column in Ticket. |

Use `make test-late` and `make test-ticket` for the native checks. `make bench-ticket` prints fresh accounting timings without replacing the archived measurements. The input forecasts and due class are ready before a timed update. The clock excludes model inference, transport and final-label arrival.
