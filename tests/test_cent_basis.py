"""Keep the historical representation and the two price controls distinct."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import zipfile
import numpy as np

from scripts import cent_archive
from src.quotes import features


class CentFeatures(TestCase):
    def setUp(self):
        grid = np.zeros((250, 7))
        grid[:, :4] = [3, 100000.5, 100000.4, 2]
        grid[123:, 1:3] = [100000.6, 100000.3]
        grid[124:, 1:3] = [100000.7, 100000.4]
        grid[:, 5] = 5
        grid[:,6] = .005
        self.grid = grid

    def test_tie_exactly_once_and_same_history_at_forecast_time(self):
        x,y,r,*_ = features(self.grid)
        xd,yd,rd,*_ = features(self.grid,basis="directions")
        xc,yc,rc,*_ = features(self.grid,basis="cents")
        self.assertEqual(np.flatnonzero(y!=yd).tolist(), [122])
        self.assertEqual((y[122],yd[122],yd[123]), (2,1,2))
        np.testing.assert_array_equal(yd,yc)
        np.testing.assert_array_equal(rd,rc)
        np.testing.assert_array_equal(r[:123], rd[:123])
        np.testing.assert_array_equal(r[243:], rd[243:])
        self.assertEqual(np.sum(np.any(r!=rd,axis=1)),120)
        self.assertEqual(xd[123,8],x[123,8])
        self.assertGreater(xd[123,8],0)
        self.assertEqual(xc[123,8],0)
        self.assertEqual(xc[123,11],0)
        self.assertEqual(x[123,11],1)
        self.assertEqual(xc[124,8],np.float32(.1))
        self.assertEqual(xc[124,4],np.float32(.3))
        self.assertEqual(xc[124,25],np.float32(.6))

    def test_invalid_units_fail_in_the_correct_mode(self):
        broken=self.grid.copy()
        broken[80,1] += .001
        for b in ("directions","cents","mystery"):
            with self.assertRaises(ValueError):
                features(broken,basis=b)
        broken=self.grid.copy()
        broken[80,6]=1.001
        features(broken,basis="directions")
        with self.assertRaisesRegex(ValueError,"travel"):
            features(broken,basis="cents")

    def test_cent_arithmetic_matches_integer_fixture_at_all_windows(self):
        rng = np.random.default_rng(12)
        grid=self.grid
        bids=rng.integers(2_000_000,3_000_000,size=len(grid))
        asks=bids+rng.integers(1,30,size=len(grid))
        travel=rng.integers(0,500_000,size=len(grid))
        grid[:,1]=asks/100
        grid[:,2]=bids/100
        grid[:,6]=travel/200
        sums=asks+bids
        x,y,*_=features(grid,basis="cents")
        np.testing.assert_array_equal(y[:-1],np.sign(np.diff(sums))+1)
        for j,w in enumerate([1,4,20,120]):
            move=[(sums[i]-sums[max(0,i-w)])/200 for i in range(len(grid))]
            distance=[sum(travel[max(0,i-w+1):i+1])/200 for i in range(len(grid))]
            np.testing.assert_array_equal(x[:,8+5*j],np.float32(move))
            np.testing.assert_array_equal(x[:,10+5*j],np.float32(distance))


class CentArchive(TestCase):
    def test_changed_and_unchanged_members(self):
        with TemporaryDirectory() as folder,patch.object(cent_archive,"FILES",("a","b")):
            base=Path(folder)
            src=base/"old"
            alt=base/"new"
            for d in (src,alt):
                d.mkdir()
                (d/"a").write_bytes(b"same")
                (d/"b").write_bytes(d.name.encode("ascii"))
            z=base/"cents.zip"
            cent_archive.pack(src,alt,"cents",z)
            with zipfile.ZipFile(z) as archive:
                self.assertEqual(archive.namelist(),["b","index.json"])
            cent_archive.restore(src,z,"cents",base/"ok")
            for name in ("a","b"):
                self.assertEqual((base/"ok"/name).read_bytes(),(alt/name).read_bytes())
            with self.assertRaises(ValueError):
                cent_archive.restore(src,z,"directions",base/"wrong")
            (src/"b").write_bytes(b"changed original")
            with self.assertRaisesRegex(ValueError,"mismatched"):
                cent_archive.restore(src,z,"cents",base/"changed")
            with zipfile.ZipFile(z,"a") as writer:
                writer.writestr("extra",b"x")
            with self.assertRaisesRegex(ValueError,"file list"):
                cent_archive.restore(src,z,"cents",base/"bad")
