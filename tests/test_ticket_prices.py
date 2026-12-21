"""Synthetic bounded NPY tapes and exact signed schedule checks. No NumPy."""

from fractions import Fraction
from io import BytesIO
from itertools import combinations
from math import nextafter
from struct import pack
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from scripts import ticket_prices as p

N, Q, M = 3597, 10_000_000, 16_384
LEGAL = list(range(0, 45, 5))
FORECAST = pack("<3i", Q, 0, 0)
FULL = pack("<5H", *([M] * 5))
CONTROL = pack("<4d", 0, 0.5, 0.25, 0.25)


def tape(*, headers=None, extra=False, **changes):
    """Write all five C-order arrays. Optional replacements touch their first bytes."""
    arrays = {
        "base": ("<i4", (N, 4, 3), FORECAST * (4 * N)),
        "target": ("<i4", (N, 4, 3), FORECAST * (4 * N)),
        "labels": ("|u1", (3600,), bytes(3600)),
        "levels": ("<u2", (N, 5), FULL * N),
        "controls": ("<f8", (N, 4), CONTROL * N),
    }
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for key, (dtype, shape, data) in arrays.items():
            header = dict(descr=dtype, shape=shape, fortran_order=False)
            header.update((headers or {}).get(key, {}))
            text = repr(header).encode("ascii").ljust(117) + b"\n"
            prefix = b"\x93NUMPY\x01\0" + pack("<H", len(text)) + text
            edit = changes.get(key, b"")
            archive.writestr(key + ".npy", prefix + edit + data[len(edit) :])
        if extra:
            archive.writestr("unlisted.npy", b"")
    return stream


class TicketPrices(unittest.TestCase):
    def test_baseline_tolerance_matches_proved_rounding_bound_on_both_sides(self):
        # Two correct and two wrong certain forecasts have mean loss 1/2.
        base = [[(Q, 0, 0)] * 4]
        with patch.object(p, "N", 1):
            for shift in (0, 17):
                unit = p.SCALE << shift
                bound = 301 * unit // 10**9
                for sign in (-1, 1):
                    near = unit // 2 + sign * (bound - 1)
                    result = p._losses(base, base, [0, 1, 0, 1], [[0]], [near], shift)
                    self.assertEqual(result, [[unit // 2]])
                    for gap in (bound, unit // 2_000_000):
                        far = unit // 2 + sign * gap
                        with self.assertRaisesRegex(ValueError, "baseline mismatch"):
                            p._losses(base, base, [0, 1, 0, 1], [[0]], [far], shift)

    def test_exact_cardinality_even_with_all_negative_weights(self):
        # Removing the four mandatory unused positions after each pick
        # except the last gives a bijection to ordinary subsets of size 9.
        for scores in ([-31 + j % 19 for j in range(44)], [(5 * j) % 19 - 8 for j in range(45)]):
            best = max(
                sum(scores[j + 4 * i] for i, j in enumerate(subset))
                for subset in combinations(range(len(scores) - 32), 9)
            )
            self.assertEqual(p._optimum(scores), best)

    def test_flat_tape_tied_experts_and_last_600(self):
        early = pack("<5H", M, 0, M, M, M)
        late = pack("<5H", M // 2, 0, M, M, M)
        rows = p.read_day(tape(levels=early * (N - 600) + late * 600))
        self.assertEqual(
            [r["policy"] for r in rows], ["average", "guarded", "tilted", "r0", "r49", "r99"]
        )
        for row in rows:
            self.assertEqual((row["worst"], row["regret"], row["expert"]), (0, -0.25, 2))
            self.assertEqual(row["breach"], 0)
            row["check"](LEGAL, [j + 1 for j in LEGAL])
        self.assertEqual([r["zeros"] for r in rows], [0, 0, N, 0, 0, 0])
        self.assertEqual([r["late"] for r in rows], [0, 0.5, 0, 1, 1, 1])
        self.assertEqual(rows[0]["fraction"], 0)
        self.assertEqual(rows[1]["fraction"], (N - 300) / N)
        for bad in (
            LEGAL[:-1],
            LEGAL[::-1],
            [-1] + LEGAL[1:],
            LEGAL[:-1] + [N],
            [1] + LEGAL[1:],
            [False] + LEGAL[1:],
        ):
            with self.assertRaisesRegex(ValueError, "illegal"):
                rows[0]["check"](bad, LEGAL)
            with self.assertRaisesRegex(ValueError, "illegal"):
                rows[0]["check"](LEGAL, bad)

    def test_strict_breach_either_side_of_the_same_displayed_price(self):
        for tick in (-1, 0, 1):
            scores = [p.SCALE // 10_000 + tick] * N
            row = p._row("guarded", scores, [[0] * N] * 4, p.SCALE, [M] * N)
            self.assertEqual(row["worst"], 0.0001)
            self.assertIs(type(row["breach"]), int)
            self.assertEqual(row["breach"], int(tick > 0))

    def test_sub_ulp_prices_select_different_expert_and_schedule(self):
        ten = LEGAL + [45]
        levels = bytearray(FULL * N)
        for i in range(N):
            if i not in ten:
                levels[10 * i : 10 * i + 2] = pack("<H", 0)
        target = pack("<3i", 0, Q, 0) * (4 * N)
        normal = pack("<4d", 0, 0.5, 0.5, 0.75)
        special = pack("<4d", 2**-100, 0.5, nextafter(0.5, 0), 0.75)
        controls = normal * 45 + special + normal * (N - 46)
        row = p.read_day(tape(target=target, levels=levels, controls=controls), exact=False)[1]
        # At binary64 output precision both schedules show 1 and 0.5.
        # Exact excess must omit start 45. Exact regret against expert 2
        # must include it, even though expert 1 rounds to the same price.
        self.assertEqual((row["worst"], row["regret"], row["expert"]), (1.0, 0.5, 2))
        self.assertEqual(row["breach"], 1)
        row["check"](LEGAL, ten[1:])
        with self.assertRaisesRegex(ValueError, "nonoptimal"):
            row["check"](ten[1:], ten[1:])
        with self.assertRaisesRegex(ValueError, "nonoptimal"):
            row["check"](LEGAL, LEGAL)

    def test_last_label_and_nontrivial_quantized_forecast(self):
        k = M // 2 + 1
        target = pack("<3i", 1, Q - 1, 0) * (4 * N)
        levels = bytes(10 * (N - 1)) + pack("<5H", 0, k, 0, 0, 0)
        controls = pack("<4d", 0, 0, 1, 1) * (N - 1) + pack("<4d", 0.25, 0, 1, 1)
        archive = tape(target=target, levels=levels, controls=controls, labels=bytes(N + 2) + b"\1")
        row = p.read_day(archive, exact=False)[2]
        share = Fraction(k * (Q - 1), M * Q)
        final_loss = (3 * share**2 + (1 - share) ** 2) / 4
        self.assertEqual(row["worst"], float((final_loss - Fraction(1, 4)) / 9))
        self.assertEqual(row["regret"], float(final_loss / 9))
        witness = LEGAL[:-1] + [N - 1]
        row["check"](witness, witness)

    def test_optional_proof_rejects_nonmaximal_level(self):
        archive = tape(levels=pack("<5H", M, M, M, M - 1, M))
        with self.assertRaisesRegex(ValueError, "nonmaximal"):
            p.read_day(archive)
        self.assertLess(p.read_day(archive, exact=False)[4]["fraction"], 1)

    def test_validation_also_applies_when_level_proof_skipped(self):
        for change in (
            dict(extra=True),
            dict(headers={"labels": dict(descr="|i1")}),
            dict(headers={"levels": dict(shape=(5, N))}),
            dict(headers={"controls": dict(fortran_order=True)}),
            dict(base=pack("<3i", Q + 1, -1, 0)),
            dict(target=pack("<3i", Q - 1, 0, 0)),
            dict(labels=b"\3"),
            dict(levels=pack("<H", M + 1)),
            dict(controls=pack("<d", 0.000002)),
            dict(controls=pack("<2d", 0, float("nan"))),
            dict(controls=pack("<2d", 0, -0.01)),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p.read_day(tape(**change), exact=False)
        for malformed in (b"broken", bytes((1 << 20) + 1)):
            with self.assertRaises(ValueError):
                p.read_day(BytesIO(malformed))


if __name__ == "__main__":
    unittest.main()
