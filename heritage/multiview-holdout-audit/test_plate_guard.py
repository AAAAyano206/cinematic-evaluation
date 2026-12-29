import unittest
import numpy as np
from plate_guard import evaluate

class Guard(unittest.TestCase):
    def setUp(self):
        self.a=np.random.default_rng(95).integers(0,256,(220,330,3),dtype='uint8')
        self.box=(65,88,158,155)
    def test_clean(self):
        r=evaluate(self.a,self.a,self.box,[(100,121,22,22)])
        self.assertEqual(r['outside_changed'],0)
        self.assertEqual(r['wheel_profiles'][0]['correlation'],1)
    def test_inside(self):
        b=self.a.copy()
        b[110:120,97:109]=255
        r=evaluate(self.a,b,self.box)
        self.assertEqual(r['outside_changed'],0)
        self.assertGreater(r['box_mae'],0)
    def test_move(self):
        r=evaluate(self.a,np.roll(self.a,3,axis=1),self.box)
        self.assertAlmostEqual(r['background_flow']['median_px'],3,delta=.1)
        self.assertGreater(r['outside_gt16'],.8)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            evaluate(self.a,self.a[:80],self.box)
        with self.assertRaises(ValueError):
            evaluate(self.a,self.a,(0,0,329,219))
    def test_flat(self):
        z=np.zeros_like(self.a)
        r=evaluate(z,z,self.box,[(100,121,22,22)])
        self.assertIsNone(r['wheel_profiles'][0]['correlation'])
        self.assertNotIn('median_px',r['background_flow'])
