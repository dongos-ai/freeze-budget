# Data quality amendment · 2026-12-19 UTC

The first run under PROTOCOL.md aborted during quote preparation, before fitting or evaluating any classifier on the test tapes. September 1, 2026 had only 152,079 qualifying anchors, below 160,000. Its longest receipt gap was 10,050.027995 seconds. These are properties of the sample, not attribution of an exchange outage. The other 32 test days passed.

Keep the threshold. Use the 32 passing test days for the main estimates, still equal weighted, using the same block resampling scheme. Retain the failed day, mark it, and show the result for all 33 days separately. Do not replace or silently drop a date. This is an amended analysis, not a pass of the original 33-day design. The loader accepts this one known exception only when its observed coverage and gap match. A different failure must stop the run.

A synthetic causality test also found that the three trailing frequencies summed to less than one during the first 119 half-second intervals. Use the actual count plus smoothing in the denominator before a full window is available. Neither training nor decision indices include those warmup rows. A stress test of the LP on one artificial day needed more than 40 iterations to reach 0.001. Give the synthetic test 100 iterations. The training cap, tolerance, primary comparison and decision rule are unchanged.
