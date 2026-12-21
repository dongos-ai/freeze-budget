# How many random choices does a stress test need?

December 21, 2026. A computational follow-up on fully known losses. The [equal-ticket study](BREACH-RESULTS.md), [fractional prices](FRACTIONAL-RESULTS.md), [October 4 optimum](SHARP-FOUR.md) and [large-integer constructions](REWEIGHT-RESULTS.md) have already been seen. The earlier examples also reveal that some small rational targets can be attained. This question arose from their denominators. No claim of new data or prospective model validation.

## Integer resolution

Keep the original 76 Tilted tapes. On each tape keep the 3,270 starts with greatest signed loss, breaking ties in index order. Each ticket uses nine starts at least five half-second positions apart. Use the original exact stored binary64 values and the exact threshold of one ten-thousandth. A ticket breaches if its mean excess loss strictly exceeds that threshold.

The original experiment used one uniform index with 3,270 values. Now add an independent uniform index with exactly *q* values. The two indices choose a row in a table of **3,270 q** equally likely tickets. Repetitions are allowed. Every start must occur exactly **9 q** times. The inclusion condition applies across the whole table. Conditional on the second index, inclusion need not be uniform. Choosing between q separately valid original lotteries cannot beat the original optimum.

Use every integer q from 1 through 32, including the six powers of two corresponding to zero through five extra fair bits. The choice covers the first five bits and all intermediate table widths. The experiment concerns exact size. A separate result for a maximum width takes the best feasible probability up to that width. This is a specified family of tables. Other admissible uniform sizes, multiples of 1,090 that are not multiples of 3,270, are outside it.

## Fixed endpoints

For each date use the strongest proved lower bound already available on b = 3,270 times the probability of breaching. A feasible table must have at least ceil(q b_lower) breaches by integrality. Check whether this simple price suffices at **all 2,432 date and width pairs**. Repeat the original construction for the 68 dates already exact. For each remaining pair, seek a legal table by existing constructions, composition and changes of assignment as needed. Use the original table repeated q times as a fall-back. For every unresolved case list the gap in counts. A search failure supplies no lower bound. Preserve unsuccessful search notes. A later mathematical proof may improve a bound if labeled separately.

A result is exact only when a lower bound and an independently checked table agree. Store compressed integer multiplicities or sums of certified tables. Check inclusion, complete mass, support, spacing and loss signs with integer arithmetic. Compare exact rational probabilities, including the mean across the same 76 dates and the widths at which additional resolution makes the optimum worse. Do not treat the number of rows with multiplicity as the number of distinct schedules. The unrestricted optimum and the size of a sparse support are separate questions. No inference about actual outage frequencies or investment performance follows.
