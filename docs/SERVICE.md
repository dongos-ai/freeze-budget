# Should the subscriber wait for all five forecasts?

**On a single CPU thread, exposing the current forecast first cut its median availability time from 7.84 to 1.96 µs.** The service still computed the remaining horizons. This reduced the time until a particular forecast could be read. Completing the whole bundle took slightly longer.

![Daily mean forecast loss versus the simulated deadline](../results/deadline.svg)

This is a separate [engineering experiment](DEADLINES.md), designed after the market study. It reuses the 12 BTC dates in 2025. The clocks were measured and the deadlines simulated. We observed no production publication process.

## Three schedules for the same work

The [exporter](../src/forest.py) flattens numerical splits of five fitted classifiers into 1,125 trees with 32,625 nodes. The [C++20 evaluator](../src/forest.cpp) traverses them in training order and accumulates three class logits per horizon. The first model predicts the next half-second move. All modes compute it before the other four.

- **Atomic** exposes nothing until all five probability vectors are ready.
- **Current first** exposes the next-move probabilities as soon as the first model finishes.
- **Progressive** also records interim probabilities after 10, 25 and 50 boosting iterations, paying for each additional softmax and timestamp.

Each of 2,072,136 requests per mode starts with its own ready feature vector and the trailing probabilities. If no result arrives before the deadline, we score those trailing probabilities. An arrival at the deadline counts as ready. Every test row from index 121 through 172798 inclusive receives a score. Each processing path finishes the entire job. We do not speed up completion by dropping slow examples.

The maximum absolute probability discrepancy against scikit-learn was **4.45 × 10⁻¹⁶ or less**. The harness checked all five final vectors on every request in every mode, and the three interim vectors on 12,288 evenly spaced requests. The [tests](../tests/test_forest.py) check exact split ties, invalid child pointers, incomplete results and timing boundaries.

## Timing and loss

| Mode | First output p50 / p99 | Full current p50 / p99 | Whole bundle p50 / p99 | Timed bundles/s |
|---|---:|---:|---:|---:|
| Atomic | 7.84 / 26.84 µs | 7.84 / 26.84 µs | 7.84 / 26.84 µs | 97,970 |
| Current first | 1.96 / 5.69 µs | 1.96 / 5.69 µs | 8.01 / 26.64 µs | 97,241 |
| Progressive | 0.20 / 0.91 µs | 2.19 / 5.98 µs | 8.68 / 30.45 µs | 90,485 |

The table reports the median of twelve daily quantiles. Timed throughput divides all requests by the sum of their measured service intervals. The evaluator runs in one thread on a Ryzen 7 9800X3D under WSL2. Within consecutive chunks of 2,048 examples we vary mode order after warmup. We include traversal, softmax, stores and intermediate clock reads. The scope excludes quote parsing, feature computation, transport, synchronization with another process and Python array setup. The benchmark process peaked at about 486 MiB including retraining and reference data. These are warm kernel timings. The 500 ms publication grid is much longer than the tested deadlines.

| Simulated budget | Atomic loss | Current first | Progressive | Progressive fallback |
|---:|---:|---:|---:|---:|
| 0 µs | .054736 | .054736 | .054736 | 100% |
| 0.5 µs | .054736 | .054736 | .053995 | 22.20% |
| 1 µs | .054736 | .054709 | .051318 | 0.28% |
| 2 µs | .054736 | .054387 | .051468 | 0.08% |
| 5 µs | .054668 | .053942 | .053153 | 0.06% |
| 20 µs | .053914 | .053322 | .053319 | 0.01% |
| No limit | .053320 | .053320 | .053320 | 0% |

**At 5 µs** the current-first approach serves a finished current forecast on 96.39% of rows versus 19.53% when waiting for the whole bundle. That distinction matters more than a change in total throughput in this experiment.

## Why did less time appear to help?

The 1 µs progressive forecast scored better than the completed one on all twelve dates. We investigated this [after seeing the curve](DIAGNOSTIC.md). On each date, keep the number of responses served at each model depth fixed and imagine permuting their assignments across rows. Its expected loss is exactly the weighted sum of full-day losses at the individual depths.

| Component at 1 µs | Half-Brier difference |
|---|---:|
| Different depths, averaged over row assignments | −.001578 |
| Actual timing assignment versus that mixture | −.000424 |
| Total versus waiting for completion | −.002002 |

About 79% of the difference is explained by the mixture of forecasts alone. The rest is an association with which examples finished early. Processing time can correlate with the path through the trees. We did not randomize difficulty, and we cannot attribute the association to any single hardware mechanism.

**A strong objection is that the full forecast was a poor benchmark.** Using 25 iterations on every row regardless of time achieved .051456 on these dates, close to the observed .051318. It beat 75 iterations on all twelve 2025 days. A retrospective choice of a fixed depth on the 2023 calibration dates would still pick 75 iterations (.042562 versus .042811 at 25). Selecting 25 after seeing 2025 would use future data. This rules out a simple interpretation that shorter deadlines are inherently beneficial. On new traffic one should re-evaluate the depth, the timing distribution and the transport cost.

[Measurement details](../results/service.json) · [Chunk observations](../results/service_blocks.csv) · [Daily latencies](../results/service_daily.csv) · [All loss curves](../results/deadlines.csv) · [Daily counts](../results/deadline_daily.csv) · [Fixed depths](../results/stages.csv) · [Decomposition](../results/decomposition.csv) · [Daily decomposition](../results/decomposition_daily.csv)
