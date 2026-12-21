"""Release assertions on the archived summaries, separate from ticket validity."""

from contextlib import redirect_stdout
from io import StringIO
from math import fsum
from unittest import TestCase
from unittest.mock import patch

import verify_breach as audit


def receipt(rows):
    # Isolate the reporting gate. The certificate tests exercise verify().
    output = StringIO()
    with (
        patch.object(audit, "verify", return_value=rows),
        patch("sys.argv", ["verify_breach.py"]),
        redirect_stdout(output),
    ):
        audit.main()
    return output.getvalue()


class BreachRelease(TestCase):
    def setUp(self):
        self.rows = list(audit.records(audit.ROOT / "breach/daily.csv"))

    def test_archived_counts_and_pooled_chronological_severity(self):
        report = receipt(self.rows)
        self.assertIn("[0.320790%, 0.322309%]", report)
        self.assertIn("35.592709%", report)
        self.assertEqual(report.count("arbitrary-law gap"), 8)
        reference = list(audit.records(audit.ROOT / "lower/daily.csv"))
        counts = [int(r["chronological"]) for r in self.rows]
        self.assertTrue(all(n > 0 for n in counts))
        self.assertEqual(sum(counts), 88_455)
        # Both ledgers use the same column name for different quantities.
        costs = [float(r["chronological"]) * 1e6 for r in reference]
        self.assertAlmostEqual(fsum(costs) * audit.M / sum(counts), 94.973181, places=6)
        self.assertAlmostEqual(costs[38] * audit.M / counts[38], 192.37, places=2)

    def test_weaker_or_changed_release_cannot_report_success(self):
        for update, message in (
            ({"exact": "1"}, "sharpness"),
            ({"discrete_exact": "0"}, "sharpness"),
            ({"lower": "15/2"}, "interval"),
            ({"breaches": "9"}, "panel"),
            ({"min_overrun": "1916"}, "panel"),
            ({"chronological": "1131"}, "panel"),
        ):
            changed = self.rows.copy()
            changed[1] = {**changed[1], **update}
            with self.subTest(update), self.assertRaisesRegex(ValueError, message):
                receipt(changed)
        # A marginal total can stay fixed while the featured example changes.
        self.rows[38]["breaches"], self.rows[0]["breaches"] = "9", "18"
        with self.assertRaisesRegex(ValueError, "November 8"):
            receipt(self.rows)
