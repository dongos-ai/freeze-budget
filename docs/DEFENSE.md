# Defend the decision to keep the baseline

[Paper](../paper/manuscript.pdf) · [Two-minute outage demo](#a-two-minute-demonstration) · [Lottery exercise](#a-whiteboard-exercise-on-november-8) · [Independent exercise](../review/README.md) · [Evidence and ownership](#evidence-and-ownership)

## Five minutes under cross-examination

Open [Ticket](../ticket.html) and [Lead](../lead.html) side by side. Predict each answer before changing the display. Both use half-Brier loss, half the squared distance from the realized class vector. Lower is better.

### Can the limit survive an outage chosen after the fact?

**0:00–0:45 · Find the apparent violation.** Choose ETH, October 1, reserve 49 and *Excess vs Average*. The worst schedule relative to the fitted blend hides nine runs of four half-second forecasts, with at least one healthy refresh between runs. Start 7 alone costs nearly **499** millionths per miss. How can the limit be **100**?

**0:45–1:45 · Derive the test.** Each debit averages four signed loss differences from rounded Average, in millionths. Reserve 49 for each unused place. One start can spend $9\times99-8\times49=499$. Nine together can spend 891. Rounding changes baseline loss by less than 0.301 per miss, so the nine-stall mean stays below 100. The worst realized mean that day was **99.0057**.

At start $i\ge5$ the latest compatible predecessor ends at $(i-5)+3=i-2$, exactly the last final label. Maximize total settled debit over up to eight compatible predecessors, padding empty places with 49. Add the current start’s worst debit over its four unknown labels. [Check](TICKET-PROOF.md) that the sum fits 891 and the next interpolation level, if any, fails. What breaks if a booked class changes? Try the [41-start counterexample](../examples/late_settlement.cpp).

**1:45–2:45 · Why keep Average?** Switch to *Expert regret*. Maximize mean loss minus one expert’s loss over all legal schedules and experts, separately for each policy. Reserve 49 reduced regret versus Average on [74 of 76 ETH transfer dates](TICKET-RESULTS.md#paired-calendar-uncertainty). Mean saving was 124.398 millionths. The paired 95% interval using seven-day blocks was [113.433, 135.403]. Its lower endpoint had to exceed **5,000**. Reserve 99 beat 49 on 73 dates.

Could a finer grid rescue it? On one legal schedule, substitute a lower bound on each achievable loss against one fixed expert. This bounds worst regret from below and savings from above. [Even the continuous ceiling](../ticket.html#ceiling) falls short on every date. That [post hoc bound](CEILING-RESULTS.md) fixes the forecast endpoints, one level per bundle and the padded safety requirement.

### Could a shared benchmark explain the ETH gain?

**2:45–3:30 · Change only the opponent.** [Lead](LEAD-RESULTS.md) moves the cutoff one bin earlier and resets both paths on 3,596 common starts. Keep those forecasts fixed. Across BTC and ETH on the same 76 dates, early wins on **152 of 152 instrument-days** under *Each clock’s own*. Switch to *Same six* and it wins **once**. Try *Early three* and it wins 147 times. Could different maximizing schedules alone explain the original gain?

**3:30–4:30 · Exchange witnesses.** Write $d(S)$ for early minus ordinary mean loss on schedule $S$. Against any shared set, take an ordinary maximizing schedule $S_o$ **and its expert** as a candidate for early regret $R_e$. Subtract ordinary regret $R_o$. The expert cancels. Reverse the roles with $S_e$.

$$
\min_S d(S) \le d(S_o) \le R_e-R_o \le d(S_e) \le \max_S d(S).
$$

**4:30–5:00 · Try to refute it.** On [ETH, October 29](LEAD-BOUND.md), in raw half-Brier units, the own-clock change was **−0.26109**. Even the minimum $d(S)$ was only **−0.08335**. No shared set can explain that gain. All six give **+0.10637**. Some experts see a newer book. This post hoc comparison cannot establish what a publisher could deliver 500 ms earlier.

**Reproduce before the interview.** From the repository root, run `python -B -S verify_ticket.py --exact` and `python -B -S verify_cross.py --json` for the [safety test](CHECKS.md#nine-stall-safety-and-the-hindsight-ceiling) and [four benchmark comparisons](CHECKS.md#one-bin-earlier-with-a-common-benchmark). In `python -B -S scripts/lead_envelope.py results --json`, find `below` for BTC (29) and ETH (59). These counts use the original paired tapes. The [complete-history replay](WARMUP.md) preserves all 151 reversals after recalibration and a reset three starts later.

## A two-minute demonstration

**0–25 seconds.** Sketch 3,600 half-second forecasts. Erase four consecutive forecasts nine times, leaving at least one refresh between stalls. Exactly 99% arrive. Which price moves did the subscriber miss? The target is the next half-second midpoint direction, down, flat or up. Half-Brier loss is half the squared distance from the realized class vector. Lower is better.

**25–55 seconds.** Open the [two-venue comparison](../venues.html). On 213 paired dates, Envelope reduced worst nine-stall regret against a hindsight expert by 13.35% relative to Average. It failed the uniform loss test. In a new year [Guarded](../reserve.html) reserved for unresolved outcomes and kept the uniform mean increase over Average below 100 millionths per missed forecast at all 1,312,905 prefixes.

**55–90 seconds.** On 76 further dates, Guarded passed under equal inclusion every day. Raise each start’s inclusion ceiling by 1% and allow zero probability. The worst expected increase exceeded 100 millionths on 72 dates. At the prespecified 10% increase, Guarded breached on all 76 dates and Tilted on none. Open [November 8](../tilt.html#example). Under Tilted the worst allowed expectation is 98.30 millionths. Offset zero costs 108.76. Move the slider.

**90–120 seconds.** Tilted saved .000967 in regret versus Average, with a 95% calendar-block interval of [.000688, .001366]. The lower endpoint had to exceed .005. The earlier transfer window retained 119 of the required 120 dates. A [later change to the opening screen](PLACEMENT-RESULTS.md#the-one-day-coverage-miss) added 27 dates for sensitivity analysis only. Keep Average.

## Five questions an interviewer should ask

1. **Where can hindsight enter?** The [reader](../src/books.py) uses source order and a strict cutoff on the running maximum of exchange timestamps. The [scheduler](../src/slots.cpp) sees the entire scored tape. Actual subscriber receipt times are unknown. The [packet test](VENUE-REPORT.md) starts with ready features. The [411 ns Guarded median](RESERVE-API.md) and [110 ns Ticket median](TICKET-RESULTS.md#one-c20-update) time only account updates.
2. **Why trust the optimum?** In the [4, 7, 4 example](FLOW.md), require two starts at distance at least two. Greedy gets stuck at 7. The endpoints give 8. Weight the two adjacent-pair constraints by three each and the count constraint by one. The resulting upper bound is 8. Flow and pricing agreed on [72 rounded objectives](FLOW.md#what-was-timed), keeping the nine-stall comparator fixed across counts.
3. **What if a label is late?** The bundle at slot $i-1$ requires labels through $i-2$. Demonstrate rejection and retry with [the C++ API](RESERVE-API.md). The publisher needs its own continuous feed. [Guarded](RESERVE-METHOD.md) sums charges for each shared target before maximizing over its possible labels. [Tilted](TILT-METHOD.md) also limits credit for unusually favorable starts. Otherwise a credit could drop out of the tail and make even the rounded baseline unaffordable. The chosen level is maximal for the current history.
4. **Can nine legal stalls attain the bound?** Divide each inclusion probability by nine. At 1.10×, the 3,270 highest loss increases exhaust the allowed mass. Give each retained start three consecutive positions in time order. Draw one offset uniformly from 0 through 1,089 and take eight more points spaced 1,090 apart. Five consecutive starts occupy at most 15 positions, so [spacing holds](TILT-METHOD.md).
5. **Why reject Guarded despite its gain?** Regret compares with an expert. Damage compares with the missing fresh forecast. At 45 stalls the additional worst damage versus Average was +.000123 [−.000204, +.000513]. The upper endpoint exceeded .0005. [Simulated timing savings](RESERVE-RESULTS.md#would-it-pay) had an interval spanning zero. Live evaluation would need matched ingress, outage and execution records.

## A whiteboard exercise on November 8

Hold Tilted’s retained starts fixed. Each has inclusion probability $9/3270$. The other 327 have zero. Let $D$ be the schedule’s mean increase over Average in millionths of half-Brier per miss. Inspect [start 3, occurrence 1](../dependence.html#inspect). Changing its companions gives $D$ of 61.83, 108.76 and 175.79. Why does every lottery still have mean 98.30?

**Can every ticket stay below 100?** Linearity fixes $\mathbb E[D]$. To bound $\mathbb E[(D-100)_+]$, subtract 100 from each retained cost. The eleven largest entries can use at most 88 starts’ worth of offsetting probability. Sum those eleven and the 88 lowest signed costs, then divide by 3,270. For the upper bound sum only positive entries and divide by 3,270. [Legal lotteries](../scripts/joint_certificate.py) attain both bounds, **16.25 to 23.37**. Across 76 dates [all endpoints are sharp](LOWER-RESULTS.md). On 69 dates even the minimum is positive.

**Can fewer breaches raise expected overrun?** Compute $\Pr(D>100)\,\mathbb E[D-100\mid D>100]$ for [two lotteries](../frequency.html). One has 99 breaches out of 3,270 averaging 536.80 above the limit. The other has 18 averaging 3,527.84. The products are 16.25 and 19.42. Starts 2805 and 2807 each force a breach even with their best legal companions. They are two slots apart, so their probabilities add. This proves the second lottery minimizes breach probability. Another minimizer could have different severity.

**Why do seven dates still have intervals?** On October 2 every retained start has a safe completion. Can all starts use theirs at once? The [price bound](BREACH-RESULTS.md#certificates) requires $3270\Pr(D>100)\ge7.6278$. With 3,270 equal tickets this forces at least eight breaches. One construction attains eight. Unequal weights allow a fractional value of $3270\Pr(D>100)$. The [first proof](../verify_breach.py) covers all 76 equal-ticket minima and 68 unrestricted ones. On [October 4](SHARP-FOUR.md), a matching lottery and price raise the latter count to 69. The [next search](REWEIGHT-RESULTS.md) narrows all seven remaining intervals. Feasibility proves only one side. Exact signs use the stored binary64 losses and the rational limit $1/10000$ in raw units.

**How can both witnesses be optimal if I can do better with weights?** A 3,270-ticket minimum covers equally likely tickets. Consider three starts costing +1 and three costing −1, drawing three each time with equal inclusion probabilities. A safe ticket contains at most one positive. The mean number of positives must be 1.5. That requires breach probability at least 1/4, which rounds up to two breaches if there are six tickets. [Construct both lotteries](../frequency.html#weights) and then [check the eight different real tapes](FRACTIONAL-RESULTS.md). The upper endpoints are feasible. Proving that a smaller probability is impossible requires a lower bound.

**Why go beyond pairwise swaps?** Conflicting occurrences on a line must fall on opposite rows. A connected chain of those conflicts can force an entire block to move. The [component proof](COMPONENT-TRADE.md) turns the best reassignment of two schedules with fixed anchors into a search over the two orientations of each free connected component. It certifies the best local exchange. A failed search across many schedules supplies no global lower bound.

**Why is mixing the two original optima suboptimal?** The minimum-frequency law has no incentive to reduce harm within the set of 18 breaches. Its severity is one possible value. [Minimize overrun subject to that same frequency](FRONTIER-RESULTS.md) and new companion assignments cut the expected overrun to 18.28. Now try 58.5 expected breaches. The [exporter](../scripts/frontier_ticket.py) interpolates two neighboring solutions on the lower curve and checks each resulting marginal. A common supporting line proves no other lottery is better at that budget.

### Can a larger table make risk worse?

Pick the [October 31 example](../resolution.html#dayPanel). Compare widths 2, 3 and 4. Every width gives each retained start the same inclusion probability. What breaks the intuition that a wider table can always copy a smaller one?

To answer without the code, multiply each width by the lower bound of about 12.401 breaches per 3,270 draws and round **up**. Compare $25/6540$ with $38/9810$. At width four, repeat the width-two table and check that it hits the lower bound. The fixed width-three table cannot split into two identical copies of the width-two table. A width cap would allow the width-two solution.

For the harder question, set $C(q)=\lceil qL\rceil$. Given tables attaining all earlier bounds, prove that a join is possible precisely when $C(q)/q$ fails to set a strictly lower record. [Check the proof](RESOLUTION-RESULTS.md) and derive why the 34 new assignments were necessary within this construction. Close by explaining why seven unrestricted minima can still be unknown.

## Which result would survive a change of assumptions?

**How much depends on hindsight?** At 1.10×, applying [yesterday’s maximizing weights](PLACEMENT-RESULTS.md#how-much-did-hindsight-buy) to Guarded gave 27 breaches versus 75 with today’s optimum on the same 75 dates. Neither count estimates a subscriber’s incident rate.

**What if both policies see the same outages?** Under a [symmetric ±1% band](PLACEMENT-RESULTS.md#why-the-signs-differ), Tilted beats Guarded for every allowed distribution on 68 of 76 dates. Yet for any one distribution held fixed across dates, Tilted costs 6.87 to 20.77 millionths more on average. Four large losses outweigh frequent small gains.

**What can an offline check establish?** Run `python -S verify_all.py` from the repository root. The bound and a matching schedule distribution certify a finite optimum even if the search used the same tapes repeatedly. The [full replay](CHECKS.md) separately reconstructs quotes, models and intervals. Neither supplies subscriber telemetry or a fresh holdout.

**How late can final labels arrive?** Suppose the last four compatible predecessors can still receive labels. Explain why testing them one at a time suffices. Give a counterexample when the last six are pending. Compare with the [streaming recurrence](LATE-PROOF.md).

**Could numerical precision change the optimum?** On October 14 [one changed feature](MIDPOINT-RESULTS.md#one-changed-cell-has-a-long-tail) altered 295 Tilted losses while leaving the set of 3,270 retained starts unchanged. In the [two-price explorer](../common.html), distinguish the weight on Original in the lower bound from the probability of choosing lottery A. Why does a [positive common penalty](COMMON-RESULTS.md) rule out another, undiscovered lottery optimal on both tapes? The penalty is only about $5.74\times10^{-10}$ in raw loss units. Every deployment decision held.

## Evidence and ownership

Codex generated the implementation, experiments and analysis. Use a personal action verb only for work you performed yourself. Before an interview, rederive the five-slot state, prove the ticket argument and implement the [correction variant](../review/README.md#owner-exercise--forecast-corrections) independently. Retain a failing case, your fix and the first benchmark run. Passing the local judge provides a reproducible check. External review remains open.
