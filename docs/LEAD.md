# Can the whole forecast be ready one bin early?

December 20, 2026. An exploratory timing sensitivity on both [Ticket](TICKET.md) panels. Both histories and the account-only [late outcomes](LATE-RESULTS.md) are known. This comparison was specified before fitting the additional horizon or running the lead-time experiment. No new sample is claimed.

## Two clocks on one tape

Let $i$ be the first missing slot on the original grid. A healthy publication at $i-1$ must cover the four intervals beginning at $i$ through $i+3$. In the original replay the input includes the book at $i-1$ and the class ending there, indexed by $i-2$. There is no logical time left to turn those inputs into a forecast. In the second replay **stop the input clock at $i-2$**. This leaves 500 ms on the exchange clock for receipt, computation and delivery. Actual network and recipient times are unobserved. The schedule model and 500 ms bins remain unchanged.

Use public integer-price Bybit BTCUSDT and ETHUSDT data and the same input digests as Ticket. Train on June 2023, calibrate on July 2023, then evaluate on the 76 dates per instrument from October 1 through December 15, 2026. Retain the same observed labels. For the paired comparison use the final **3,596** eligible starts, original grid indices 122 through 3717 inclusive. Skipping the first gives both origins at least 120 prior bins. Reset both accounts and the rolling fit at this boundary. Keep the original zero-lead forecast bank and July weights. Verify the unrounded control losses against the original tapes. Do not reuse the original account levels after trimming.

## Advance every input cutoff

* The ordinary bank at $i-1$ predicts the five classes indexed by $i-1$ through $i+3$. The early bank at $i-2$ predicts those **same five** classes with horizons one through five. Use the same 28 features and gradient boosting recipe. Fit all five early models on common valid six-bin windows including the origin and all target slots. Check the native probabilities against scikit-learn.
* Carry uses the first forecast for all four ages. Ahead uses the last four. Rate uses only the trailing frequencies at the new cutoff. Fit the early Average with the same optimizer on the 3,596 July starts. Retain both instruments separately throughout.
* The trailing coefficient uses at most 240 completed four-age outcomes. The newest eligible start changes from $i-5$ to $i-6$. Keep the clipping, tail adjustment, quantization and reserve 49 fixed. Only labels through $i-3$ may be booked in the early account. Exercise the whole chain with perturbed future grids, including the very next observation after the cutoff.
* Charge the same four real labels for a start under either clock. For each clock independently maximize regret over the three clock-matched experts and every legal nine-start schedule. Check the $0.0001$ limit relative to its **own** unrounded Average. Compare the two clocks directly via mean loss and both extrema of the difference on a **common** schedule. Relative regrets with different experts alone do not establish which clock has lower loss.

Report every date, including failures. A 500 ms allowance on this clock is a modeling choice. No observation here proves packets would actually arrive by a deadline, or changes the original decision about the primary reserve.
