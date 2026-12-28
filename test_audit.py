import json
import unittest
from pathlib import Path
from audit import review, isolation

class Audit(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((Path(__file__).parent/'examples/r90.json').read_text())
        self.row=self.data['streets']['arc']['views'][0]

    def test_baseline(self):
        for d in review(self.data).values():
            self.assertEqual((d['n'],d['worse'],d['worst_view']),(6,6,6))

    def test_leak(self):
        self.row['run']['train_indices'][0]=self.row['view']
        with self.assertRaises(ValueError): review(self.data)

    def test_background(self):
        self.row['outside_expanded_box_omit_vs_plate']['changed_pixels']=1
        with self.assertRaises(ValueError): review(self.data)

    def test_incomplete(self):
        self.data['streets']['arc']['views'].pop()
        with self.assertRaises(ValueError): review(self.data)

    def test_geometry(self):
        status=isolation([2],dict(color=[1],geometry=[1,2]))
        self.assertEqual((status['geometry'],status['reference'],status['color']),('overlap','unknown','disjoint'))

class Sealed(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((Path(__file__).parent/'examples/r91.json').read_text())

    def test_rgb_duplicated_under_new_id(self):
        from sealed import verify
        self.data['fit'][0]['sha256'][1]=self.data['targets'][0]['score_sha256'][1]
        with self.assertRaises(ValueError): verify(self.data)

    def test_foreign_source(self):
        from sealed import verify
        self.data['targets'][0]['revised_sources'][0]['frame']=self.data['targets'][1]['frame']
        with self.assertRaises(ValueError): verify(self.data)

    def test_tradeoff(self):
        from sealed import verify
        report=verify(self.data)
        self.assertGreater(report['revised']['coverage'],report['multi']['coverage'])
        self.assertLess(report['revised']['depth_consistent'],report['multi']['depth_consistent'])
