"""Replay archived failure and challenge the gate using synthetic controls."""
import json
from pathlib import Path
import unittest
from gate import audit, regressions

class TestGate(unittest.TestCase):
    def setUp(self):
        base=Path(__file__).resolve().parents[1]/'results'
        self.dev,self.test=[json.loads((base/(n+'.json')).read_text()) for n in ('development','test')]
        self.g=self.test['groups']['same']

    def result(self):
        return audit(self.dev,self.test)

    def test_actual_loss(self):
        result=self.result()
        self.assertFalse(result['proposal_evidence'])
        for group in result['groups'].values():
            self.assertIn('control.fixed',group['failed'])
            self.assertIn('control.reset4',group['failed'])
            self.assertNotIn('control.linear',group['failed'])

    def test_no_phase_release_even_on_success(self):
        # Artificial records test logic only. Never persist these as evidence.
        for group in self.test['groups'].values():
            for name,e in dict(linear=4,g1=3,g2=2,g4=.4,fixed=.5,reset4=.6,
                               ancestor=3,old1=2,old2=1,transplant1=2,transplant2=.8).items():
                row=group['scores'][name]
                for t,v in zip(group['tasks'],row['trials']):
                    v.update(measured_mm=t['public'][4]+e,error=e)
                row.update(mean=e,worst=e,hits=16 if e<=1 else 0)
        out=self.result()
        self.assertTrue(out['proposal_evidence'])
        self.assertFalse(out['phase_release'])

    def test_reject_tail_and_hit_regressions(self):
        scores={k:dict(mean=m,worst=w,hits=h) for k,m,w,h in [('a',2,4,5),('b',1.6,5,6),('c',1.5,4,4)]}
        self.assertEqual(regressions(scores,['a','b','c']),['b.worst','c.hits'])
        self.assertIn('insufficient_lineage',regressions(scores,['a','b']))

    def test_drop_control(self):
        del self.g['scores']['fixed']
        with self.assertRaisesRegex(ValueError,'arm set'):self.result()

    def test_missing_trial(self):
        self.g['scores']['g4']['trials'].pop()
        with self.assertRaisesRegex(ValueError,'unequal budget'):self.result()

    def test_tamper(self):
        self.g['scores']['g4']['trials'][0]['measured_mm']+=.1
        with self.assertRaisesRegex(ValueError,'invalid error'):self.result()

    def test_duplicate(self):
        self.g['tasks'][1]=self.g['tasks'][0]
        with self.assertRaisesRegex(ValueError,'duplicate'):self.result()

    def test_rejected_parent(self):
        self.dev['recursive']['history'][-1]['parent']='g3'
        with self.assertRaisesRegex(ValueError,'invalid parent'):self.result()

if __name__=='__main__':unittest.main()
