"""Independent exact examples for the six-expert schedule ledger."""

from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from math import nextafter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from scripts import lead_witness as witness

G, L = 10_000_000, 16_384


def fixture(n=42):
    base = np.zeros((n + 1, 4, 3), dtype="<i4")
    base[:, :, 0] = G
    ticket = dict(
        base=base,
        target=base.copy(),
        labels=np.zeros(n + 4, dtype="u1"),
        levels=np.zeros((n + 1, 5), dtype="<u2"),
        controls=np.zeros((n + 1, 4), dtype="<f8"),
    )
    ticket["labels"][0] = 2
    ticket["controls"][1:, 1:] = 0.125
    shape = (n, 4, 2)
    lead = dict(
        ordinary=np.broadcast_to(np.array([-G, G], dtype="<i4"), shape).copy(),
        early=np.broadcast_to(np.array([0, G], dtype="<i4"), shape).copy(),
        change=np.broadcast_to(np.array([G, -G], dtype="<i4"), shape).copy(),
        levels=np.tile(np.array([L // 2, L // 4], dtype="<u2"), (n, 1)),
        controls=np.full((n, 4), 0.5, dtype="<f8"),
    )
    lead["controls"][:, 0] = 1
    return ticket, lead


def losses(base, target, steps, labels):
    result = []
    for i, (a, b, k) in enumerate(zip(base, target, steps, strict=True)):
        total = Fraction()
        for h in range(4):
            for c in range(3):
                p = Fraction((L - k) * a[h][c] + k * b[h][c], L * G)
                total += (p - (labels[i + h] == c)) ** 2
        result.append(total / 8)
    return result


class LeadWitness(TestCase):
    def test_all_twelve_optimizers_against_exhaustive_rational_schedules(self):
        n = 43
        old, new = fixture(n)
        rng = np.random.default_rng(7)

        def forecast():
            cuts = np.sort(rng.integers(0, G + 1, size=(n, 4, 2)), axis=-1)
            return np.diff(cuts, prepend=0, append=G, axis=-1)

        a, b, c, d = [forecast() for _ in range(4)]
        old["base"][1:] = a
        old["target"][1:] = forecast()
        new["ordinary"][:] = (b - old["target"][1:])[:, :, :2]
        new["early"][:] = c[:, :, :2]
        new["change"][:] = (d - c)[:, :, :2]
        new["levels"][:] = rng.choice([0, 1, 3123, L - 1, L], size=(n, 2))
        old["labels"][1:] = rng.integers(0, 3, size=n + 3)
        old["controls"][1:] = rng.random((n, 4))
        new["controls"][:] = rng.random((n, 4))
        result = witness._day("2026-10-01", old, new)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        unit = int(result["unit"])
        self.assertEqual(result["date"], "2026-10-01")
        # Removing four forced gaps per pair maps tickets to ordinary
        # combinations in lexicographic order. The first maximizer wins.
        legal = [
            [v + 4 * j for j, v in enumerate(row)] for row in combinations(range(n - 32), 9)
        ]
        peers = [*old["controls"][1:, 1:].T.tolist(), *new["controls"][:, 1:].T.tolist()]
        for index, (clock, base, target) in enumerate((("ordinary", a, b), ("early", c, d))):
            issued = losses(
                base.tolist(),
                target.tolist(),
                new["levels"][:, index].tolist(),
                old["labels"][1:].tolist(),
            )
            for j, (rival, entry) in enumerate(zip(peers, result[clock], strict=True)):
                diff = [u - Fraction(v) for u, v in zip(issued, rival, strict=True)]
                costs = [sum(diff[t] for t in ids) / 9 for ids in legal]
                optimum = max(costs)
                self.assertEqual(entry["expert"], j)
                self.assertEqual(entry["ids"], legal[costs.index(optimum)])
                self.assertEqual(Fraction(int(entry["price"]), unit), optimum)
                self.assertEqual(entry["value"], float(optimum))

    def test_matching_experts_can_reverse_the_comparison(self):
        old, new = fixture()
        result = witness._day("toy", old, new)
        # R49 costs 1/4 and 9/16. The early expert losses rise by 3/8.
        for clock, expected in (("ordinary", [1 / 8, -1 / 4]), ("early", [7 / 16, 1 / 16])):
            self.assertEqual([e["value"] for e in result[clock]], [x for x in expected for _ in range(3)])
            self.assertTrue(all(e["ids"] == list(range(0, 41, 5)) for e in result[clock]))

    def test_sub_display_gap_changes_the_ticket_even_with_negative_scores(self):
        old, new = fixture()
        old["controls"][1:, 1:] = 0.5
        old["controls"][-1, 1] = nextafter(0.5, 0.0)
        result = witness._day("tiny", old, new)
        first, second = result["ordinary"][:2]
        self.assertEqual(first["value"], second["value"])
        self.assertEqual(first["value"], -0.25)
        self.assertEqual(first["ids"], [*range(0, 40, 5), 41])
        self.assertEqual(second["ids"], list(range(0, 41, 5)))
        gap = int(first["price"]) - int(second["price"])
        self.assertEqual(Fraction(gap, int(result["unit"])), Fraction(1, 9 * 2**54))

    def test_malformed_restored_inputs_rejected(self):
        for field, value in (
            ("ordinary", -G - 1),
            ("early", G),
            ("change", G + 1),
            ("levels", L + 1),
            ("controls", float("nan")),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                old, new = fixture()
                new[field].flat[0] = value
                witness._day("bad", old, new)

    def test_npz_layout_and_digest_use_uncompressed_payloads(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.npz"
            data = np.arange(9, dtype="<i4").reshape(3, 3)
            np.savez_compressed(path, controls=data)
            digest = sha256()
            layout = {"controls": ("<i4", (3, 3))}
            restored = witness._read(path, layout, digest)
            np.testing.assert_array_equal(restored["controls"], data)
            self.assertEqual(
                digest.digest(), sha256(b"test.npzcontrols" + sha256(data.tobytes()).digest()).digest()
            )
            for bad in ({"controls": ("<u4", (3, 3))}, {"controls": ("<i4", (9,))}, {}):
                with self.assertRaises(ValueError):
                    witness._read(path, bad)
