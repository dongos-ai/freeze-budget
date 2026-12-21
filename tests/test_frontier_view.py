"""Keep the offline chart, price proof and the archived mixtures aligned."""

from pathlib import Path
from itertools import pairwise
from xml.etree import ElementTree
import unittest

from scripts import frequency
import verify_frontier


ROOT = Path(__file__).resolve().parents[1] / "results"


class FrontierView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d, _ = frequency.published(ROOT)
        cls.report = verify_frontier.verify(ROOT)

    def test_all_segments_use_the_certified_bends_in_millionths(self):
        laws = self.d["latest"]["laws"]
        self.assertEqual(len(laws), 8)
        self.assertEqual([d for d, r in laws.items() if r["exact"]], ["2026-10-04"])
        curves = self.d["curves"]
        self.assertEqual(list(curves), [r["date"] for r in self.report])
        self.assertEqual(sum(len(v)-1 for v in curves.values()), 1133)
        for item in self.report:
            with self.subTest(day=item["date"]):
                points = curves[item["date"]]
                self.assertEqual(points, [[float(q), float(y*10**6)] for q,y in item["points"]])
                slopes = [(v-y)/(u-x) for (x,y),(u,v) in pairwise(points)]
                self.assertTrue(all(a<0 for a in slopes))
                self.assertTrue(all(a<=b+1e-10 for a,b in pairwise(slopes)))
        self.assertEqual(frequency.render(self.d).encode("utf8"),(ROOT.parent/"frequency.html").read_bytes())

    def test_printed_curve_has_right_values_and_screen_reader_description(self):
        view = frequency.frontier_figure(self.d)
        self.assertEqual(view.encode("utf8"), (ROOT/"frontier/figure.svg").read_bytes())
        root = ElementTree.fromstring(view)
        self.assertEqual(root.attrib["role"],"img")
        self.assertEqual(root.attrib["aria-labelledby"],"ttl desc")
        labels = {tag.text for tag in root.iter() if tag.tag.endswith("}text")}
        self.assertTrue({"18.28","19.42","58.5","17.26","17.84","3.22% lower"}<=labels)
        self.assertIn("58.5 expected breaches",root.find("{*}desc").text)
