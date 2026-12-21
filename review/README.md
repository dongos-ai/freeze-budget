# Can a valid certificate hide an expensive outage?

Run from the repository root with Python 3.10 or newer. No compiler, dependencies, network or market data are needed.

~~~bash
python review/challenge.py
~~~

## Reviewer challenge

An 800-slot session has 797 potential four-slot outages. Each start receives 99 millionths of half-Brier credit. Before running the code, estimate how bad two legal stalls can be if **every prefix** stays within budget.

The baseline predicts class zero with certainty. Only starts 395 and 791, counted from zero, change the probabilities to $(0.802,0.198,0)$ for all four ages. This choice is fixed before seeing labels. A class-zero tape simultaneously realizes the worst excess for both. The [script](challenge.py) checks all prefix inequalities and every legal pair of starts.

The mean excess on the eight missed slots reaches **39,204 millionths**, 396 times the per-start credit. Both affected prefixes spend the accumulated allowance exactly. This artificial example isolates the difference between equally weighting hypothetical starts and selecting when the service fails. It makes no claim about how often this happens or whether a fitted policy proposes these forecasts.

For the actual experiment, inspect [the proof](../docs/RESERVE-METHOD.md) and [protocol](../docs/RESERVE.md). Pick a start and account for each unresolved target once. Explain what would break if the publisher stopped receiving labels when the subscriber disconnected.

## Owner exercise · Forecast corrections

Implement only [owner.py](owner.py) independently. This variant allows provisional outcomes to be revised and a budget to tighten after a correction.

Each row represents one target slot and has the form $(s,a,b,d)$. The provisional class $s$ is 0, 1, 2 or `None`. The nonnegative integer $a$ is common to all classes. The triples $b,d$ hold signed integer slopes and intercepts. Choosing class $c$ at integer level $x$ incurs $ax^2+b_cx+d_c$. All forecasts for the same target have already been combined.

A completion assigns one class per row. Unknown labels cost no corrections. At most `changes` provisional labels may be changed. A level is safe if **every** allowed completion has total charge at most `limit`. Search zero through `levels` inclusive. Zero itself may be unsafe even when an interior level works.

Return `None` if no level is safe. Otherwise return `(largest_safe, witness)`. The witness is any list or tuple of integer labels that violates the limit at the next level. Use `None` for the witness when `largest_safe == levels`. Use exact integers. Two tests exceed the exact range of binary64.

~~~bash
python review/challenge.py --check
python review/challenge.py --check --seed 781
~~~

The judge compares 94 small cases against exhaustive search and two large cases against analytic bounds. Any valid witness is accepted. Give the reviewer a proof of maximality, a complexity argument and a failing case for assuming that zero is feasible.

Codex wrote the challenge and judge. The owner implementation is blank. A passing run checks the submitted cases. It does not establish authorship or external validation.
