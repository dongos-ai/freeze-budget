"""Offline loss-budget counterexample and owner exercise. Standard library only."""

from argparse import ArgumentParser
from fractions import Fraction
from itertools import product
from random import Random


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def counterexample():
    # Probability ticks of 1/1000. A half-Brier difference is in millionths.
    baseline, proposal = (1000, 0, 0), (802, 198, 0)

    def loss(p, c):
        square = sum((v - 1000 * (j == c)) ** 2 for j, v in enumerate(p))
        require(square % 2 == 0, "fractional charge")
        return square // 2

    change = tuple(loss(proposal, c) - loss(baseline, c) for c in range(3))
    starts = 800 - 4 + 1
    spikes = (395, 791)
    # Every age gets the same forecast. The all-zero outcome tape jointly
    # attains the classwise maximum for every affected start and age.
    require(change[0] == max(change) == 39_204, "wrong adverse class")
    paid = 0
    charges = []
    tight = []
    for i in range(starts):
        cost = change[0] if i in spikes else 0
        charges.append(cost)
        paid += cost
        require(paid <= 99 * (i + 1), f"prefix {i + 1} exceeds its credit")
        if paid == 99 * (i + 1):
            tight.append(i + 1)
    require(tight == [396, 792], "the two binding prefixes changed")
    # Exhaustively choose two four-slot incidents with a live slot in between.
    total, first, second = max(
        (charges[i] + charges[j], i, j) for i in range(starts) for j in range(i + 5, starts)
    )
    require((first, second) == spikes, "a different schedule won")
    selected = Fraction(total, 2)
    require(selected / 99 == 396, "the counterexample lost its separation")
    print(f"All {starts} prefix limits hold. Equality occurs at prefixes {tight}.")
    print(f"Mean extra loss across starts = {paid}/{starts} millionths.")
    print(f"Two legal starts {first} and {second} hide 8 of 800 slots.")
    print(f"Mean extra loss on the hidden slots = {selected} millionths.")
    print(f"That is {selected / 99} times the stated per-start allowance.")


def allowed(rows, labels, changes):
    return (
        isinstance(labels, (tuple, list))
        and len(labels) == len(rows)
        and all(type(c) is int and 0 <= c <= 2 for c in labels)
        and sum(seen is not None and c != seen for (seen, *_), c in zip(rows, labels, strict=True))
        <= changes
    )


def charge(rows, labels, step):
    return sum(
        a * step**2 + b[c] * step + d[c] for (_, a, b, d), c in zip(rows, labels, strict=True)
    )


def exhaustive(rows, changes, levels, limit):
    """Tiny judge only. It never solves the large case."""
    examples = [y for y in product(range(3), repeat=len(rows)) if allowed(rows, y, changes)]
    safe = [x for x in range(levels + 1) if all(charge(rows, y, x) <= limit for y in examples)]
    return max(safe, default=None)


def cases(seed):
    # The first feasible level can be strictly positive. The budget may
    # also be exhausted before any step is taken.
    ray = ((None, 1, (-14,) * 3, (49,) * 3),)
    for limit in (4, -1, 0, 169):
        yield (ray, 0, 20, limit), exhaustive(ray, 0, 20, limit)
    rng = Random(seed)
    for _ in range(90):
        size = rng.randint(1, 5)
        rows = tuple(
            (
                rng.choice([None, 0, 1, 2]),
                rng.randint(0, 4),
                tuple(rng.randint(-40, 20) for _ in range(3)),
                tuple(rng.randint(-40, 40) for _ in range(3)),
            )
            for _ in range(size)
        )
        changes, levels = rng.randint(0, size), rng.randint(0, 24)
        limit = rng.randint(-80, 350)
        yield (rows, changes, levels, limit), exhaustive(rows, changes, levels, limit)

    # Forty identical parabolas with different vertical shifts. The three
    # unknown labels are free. The seven largest remaining shifts can occur.
    center = 2**54 + 2
    rows = tuple(
        (
            None if i <= 3 else 0,
            1,
            (-2 * center,) * 3,
            (center**2, center**2 + i, center**2 - i),
        )
        for i in range(1, 41)
    )
    largest_shift = 1 + 2 + 3 + sum(range(34, 41))
    for shortfall in (0, 1):
        limit = len(rows) * 123**2 + largest_shift - shortfall
        yield (rows, 7, 2**55 + 512, limit), center + 123 - shortfall


def check(solve, seed):
    for index, (args, expected) in enumerate(cases(seed), start=1):
        rows, changes, levels, limit = args
        answer = solve(*args)
        tag = f"case {index}, seed {seed}"
        if expected is None:
            require(answer is None, f"{tag} has no feasible level")
            continue
        require(isinstance(answer, tuple) and len(answer) == 2, f"{tag} needs a pair")
        x, labels = answer
        require(type(x) is int and x == expected, f"{tag} expected level {expected}, got {x}")
        if x == levels:
            require(labels is None, f"{tag} has no next level")
        else:
            require(allowed(rows, labels, changes), f"{tag} has an invalid completion")
            require(charge(rows, labels, x + 1) > limit, f"{tag} needs a violating completion")
    print(f"Owner implementation passed {index} cases with seed {seed}.")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="run your own implementation")
    parser.add_argument("--seed", type=int, default=62514)
    args = parser.parse_args()
    if not args.check:
        counterexample()
        return
    from owner import last_safe

    try:
        check(last_safe, args.seed)
    except NotImplementedError:
        parser.error("The independent exercise is blank. Implement review/owner.py first.")


if __name__ == "__main__":
    main()
