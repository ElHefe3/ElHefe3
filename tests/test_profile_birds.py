"""Run with python -m unittest discover -s tests -p test_profile_birds.py."""
from collections import Counter
import datetime as dt
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from banner import TZ
from profile_birds import (FLAGS, HORIZON, SHIP_IMAGE, extract_clip, hour_seed,
                           maybe_add_birds, open_sea_with_birds, read_enabled, schedule)

SAMPLE=dt.datetime(2026,12,17,16,9,tzinfo=TZ)


class Birds(unittest.TestCase):
    def test_same_hour_retries_and_change_next_hour(self):
        self.assertEqual(hour_seed(SAMPLE),hour_seed(SAMPLE.replace(minute=58)))
        self.assertEqual(hour_seed(SAMPLE),hour_seed(SAMPLE.astimezone(dt.timezone.utc)))
        self.assertNotEqual(hour_seed(SAMPLE),hour_seed(SAMPLE+dt.timedelta(hours=1)))

    def test_fair_no_forced_opening(self):
        runs=[schedule(i) for i in range(1800)]
        kinds=Counter(b.kind for run in runs for b in run)
        ratio=kinds['perch']/kinds.total()
        self.assertTrue(.47<ratio<.53)
        self.assertGreater(sum(not run or run[0].start>15 for run in runs),400)
        self.assertGreaterEqual(len(set(len(run) for run in runs)),10)
        self.assertTrue(all(0<b.start<b.end<HORIZON for run in runs for b in run))
        self.assertTrue(all(a.end<b.start for run in runs for a,b in zip(run,run[1:])))

    def test_existing_ship_and_sky_never_replaced_by_a_dock(self):
        base=(ROOT/'assets'/'banner.svg').read_text()
        match, clip=extract_clip(base)
        candidate=open_sea_with_birds(base,82)
        self.assertTrue(candidate.startswith(base[:match.start()]))
        self.assertTrue(candidate.endswith(base[match.end():]))
        self.assertAlmostEqual(clip.cycle,3.984)
        self.assertEqual(len(clip.frames),48)
        self.assertIn('id="pv-frame-clock"',candidate)
        self.assertNotIn('pv-crate',candidate)
        self.assertNotIn('pv-docked',candidate)
        self.assertNotIn('q2-far-quay',candidate)
        xml=ET.fromstring(candidate)
        for el in xml.iter():
            self.assertNotIn(el.tag.rsplit('}',1)[-1],('script','foreignObject'))
            for key,value in el.attrib.items():
                self.assertFalse(key.startswith('on'))
                if key.endswith('href'):
                    self.assertTrue(value.startswith(('data:image/','#')))

    def test_off_or_bad_config_returns_same_original(self):
        base='immutable-original'
        with TemporaryDirectory() as directory:
            f=Path(directory)/'config.json'
            self.assertEqual(maybe_add_birds(base,SAMPLE,f),base)
            for raw in ['{}','{}'+' '*513,'{"birds":false}','{"birds":"true"}','[true]','broken']:
                f.write_text(raw)
                self.assertFalse(read_enabled(f))
                self.assertEqual(maybe_add_birds(base,SAMPLE,f),base)

    def test_bad_pose_and_over_budget_fail_closed(self):
        self.assertTrue(read_enabled(FLAGS))
        base='<svg></svg>'
        self.assertEqual(maybe_add_birds(base,SAMPLE),base)
        with patch('profile_birds.open_sea_with_birds',return_value='x'*1024),patch('profile_birds.MAX_SVG_BYTES',128):
            self.assertEqual(maybe_add_birds(base,SAMPLE),base)
        with patch('profile_birds.open_sea_with_birds',side_effect=RuntimeError):
            self.assertEqual(maybe_add_birds(base,SAMPLE),base)

if __name__=='__main__':
    unittest.main(verbosity=2)
