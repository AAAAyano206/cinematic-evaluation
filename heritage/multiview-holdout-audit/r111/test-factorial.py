"""Run with Python, NumPy and OpenCV in this folder."""
import unittest
import numpy as np
from factorial import compose

class Domain(unittest.TestCase):
    def setUp(self):
        self.base=np.full((2,2,3),200,'uint8')
        self.w=self.base.copy()
        self.o=self.base.copy()
        self.w[0,0]=0
        self.o[1,1]=255
    def test_disjoint(self):
        out,counts=compose(self.base,self.w,self.o)
        self.assertEqual(counts,[1,1,0,2])
        np.testing.assert_array_equal(out[:,:,1],[[0,200],[200,255]])
    def test_overlap_even_one_channel(self):
        self.o[0,0,2]=199
        with self.assertRaises(ValueError):compose(self.base,self.w,self.o)
    def test_no_visible_wheel(self):
        out,c=compose(self.base,self.base,self.o)
        np.testing.assert_array_equal(out,self.o)
        self.assertEqual(c,[0,1,0,1])
if __name__=='__main__':unittest.main()
