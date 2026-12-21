# One forecast decision at a time

The [C++20 interface](../src/reserve.hpp) accepts a quantized baseline, a proposal and the newly arrived label. It returns the largest affordable mixture level for this potential start. The caller supplies both forecasts. [The derivation](RESERVE-METHOD.md) covers the forecast geometry, the timing assumptions and the loss bound.

Use a separate `freeze_budget::Reserve` per session and serialize calls on that instance. The default is 99 millionths of half-Brier credit per start and a shared outcome for overlapping forecasts. Each call uses fixed local storage, takes no locks, performs no I/O and retains no input pointers. GCC and Clang on x86-64 provide the signed 128-bit integer type used here.

## Run the example and tests

From the repository root on Linux, with a C++20 compiler, Make and Python 3.10+ installed, run

```sh
make build/reserve_example
./build/reserve_example
make test-reserve
```

[The publisher example](../examples/reserve_stream.cpp) holds the third decision when its label is missing, then retries the same request. [The regression test](../tests/reserve_stream.cpp) checks known answers, compares both accounting modes with the batch interface and injects reordered, duplicated and invalid inputs. The test target also checks all 10,791 decisions in the three archived certificate sessions. This route needs only the Python standard library and local artifacts.

## Caller contract

| Input | Requirement |
|---|---|
| `start` | Submit every potential start exactly once in order, beginning at zero, even if the subscriber received all updates. A session allows up to 3,000,000 accepted starts. |
| `base`, `proposal` | Each span contains 12 signed 64-bit ticks. For each of four ages, the three nonnegative class entries must sum to 10,000,000. The study uses down, flat, up order. Inputs must stay valid and unchanged during the call. |
| `label` | Omit it at starts 0 and 1. For every later start `i`, supply exactly `Label{i - 2, value}` with class 0, 1 or 2. The API rejects early, late and duplicate slot IDs. |
| `ppm`, `mode` | Configure at construction. Credit ranges from 0 to 1,000,000. Shared mode takes one worst class per unresolved target. Separate mode charges the worst class of every forecast individually. |

A successful `advance` returns `Status::ok` with a decision and advances `state().next` by one. For each coordinate with baseline tick $a$ and proposal tick $b$, recover the accepted probability from the returned level $m$.

$$
q = \frac{(16384-m)a+mb}{16384\cdot 10^7}.
$$

A level of zero is a valid decision. `settled`, `reserved` and `limit` are signed cumulative amounts in units of $1/[8(16384\cdot 10^7)^2]$ half-Brier. Use `loss(amount)` for a floating-point display. The reserved total includes settlement plus outstanding liabilities. Negative excess returns credit.

`state()` returns a read-only reference. Copy the ledger to keep a snapshot. After accepting start $i$, the five pending entries correspond to target slots $i-1$ through $i+3$. Each holds the charge conditional on each possible class. The first slot is padding at start zero. The last few outcomes can remain unresolved at session end because the reserve covers every possible completion. Realized scoring still requires those labels.

## Failure and retry

Every rejection returns an empty decision and leaves the ledger unchanged. Do not send an updated mixture after an error. Retry the same start only when its inputs can be reconstructed as of the original decision time.

| Status | Response |
|---|---|
| `missing_label` | Hold the request. Wait for the required observation. |
| `out_of_order`, `unexpected_label` | Reconcile the start and target indices against the session. |
| `invalid_class`, `invalid_forecast` | Correct the malformed input before retrying. |
| `invalid_config`, `exhausted` | Reject the configuration or stop at the session boundary. |
| `invariant_failure` | Stop and investigate a broken affordability or maximality check. |

The caller owns session identity, valid memory, label finality and publication deadlines. There is no automatic skip, late-label substitution or rollback after success. Replaying several starts after an interruption requires the original causal inputs in order. A prefix certificate alone gives no bound for a selected outage schedule.

## Batch compatibility and measurement

The existing C symbol `reserve` delegates each row to the same transition. It retains the status codes, settled and reserved double outputs, and successful prefix writes on a later error. It consumes labels only as they become due. The higher-level [Python scorer](../src/reserve.py) separately requires complete labels.

```sh
make build/bench_reserve build/reserve.txt
./build/bench_reserve build/reserve.txt --check
./build/bench_reserve build/reserve.txt 20
```

The [exporter](../scripts/export_reserve.py) runs the [standard-library verifier](../verify_reserve.py) on the three saved certificates before exporting requests. Each request carries only the observation due at that start. The [benchmark](../scripts/bench_reserve.cpp) parses those sessions and performs a full untimed pass against the archived levels and accounting outputs.

The final argument selects 1–200 repetitions. Each of two timed passes processes the same three dates in order per repetition, with a fresh account outside the timer for each date. The first brackets each native call with a monotonic clock and reports nearest-rank p50 and p99 in nanoseconds. A separate back-to-back clock baseline is reported without subtraction. The second times whole session loops including success checks and the level checksum. It reports calls per second. The JSON field `calls_per_pass` counts one timed pass across all repetitions.

These measurements isolate accounting with precomputed proposals on one thread. Feature extraction, quantization, forecast generation, distribution reconstruction, queueing and network delivery are outside the measurement. Repetition estimates host timing variability on the same fixtures. It adds no new market observations.

## Recorded result

The [saved run](../results/reserve/stream.json) used Linux 6.18.58.1 under WSL2, an AMD Ryzen 7 9800X3D and GCC 13.3.0 with the repository's C++20 release flags. It ran on a shared desktop, unpinned, while a separate public archive download was in progress. Each timed pass contained 215,820 updates over the same three dates. The state object occupied 384 bytes.

| Metric | Measurement |
|---|---:|
| Median per update | 411 ns |
| 99th percentile | 621 ns |
| Median pair of clock reads, retained in the timing | 20 ns |
| Whole-loop throughput | 2,544,877 updates/s |

The throughput pass accumulated a checksum of 351,766,080 across the chosen levels. The correctness pass before timing compares each result, which is a stronger check than this sum. These numbers concern the uniform-prefix account in this file. The [nonuniform placement study](TILT-METHOD.md) has a separate kernel with more work per update.
