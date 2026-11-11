"""Soul rate evidence distinguishes cached labels from reacquired balances."""
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('soul_rate_rules',Path(__file__).parent/'features/gold_rules.py')
r=importlib.util.module_from_spec(spec);spec.loader.exec_module(r)
def read(value):return {'value':value,'text':str(value),'full':True,'step':1}
class Snapshots(unittest.TestCase):
    def test_repeated_cached_label_does_not_create_zero_or_dilute_gain(self):
        w=r.soul_counted(r.empty(),read(1000),100)
        for at in range(101,200):w=r.soul_counted(w,read(1000),at)
        self.assertEqual(w['samples'],[(100,1000)])
        self.assertIsNone(r.rate(w['samples'],199,r.SOULS_WINDOW)[0])
        w=r.soul_counted(w,read(2000),200)
        self.assertEqual(r.rate(w['samples'],200,r.SOULS_WINDOW)[0],10)
        for at in range(201,300):w=r.soul_counted(w,read(2000),at)
        self.assertEqual(r.rate(w['samples'],299,r.SOULS_WINDOW)[0],10)
        self.assertEqual(w['samples'][-1][0],200)
    def test_actual_reopen_can_confirm_real_zero_without_reusing_frame(self):
        w=r.soul_counted(r.empty(),read(1000),100)
        w=r.soul_counted(w,read(1000),200,refreshed=True)
        self.assertEqual(r.rate(w['samples'],200,r.SOULS_WINDOW)[0],0)
        self.assertEqual(r.soul_counted(w,read(1000),200,refreshed=True),w)
    def test_spending_preserves_gain_offset(self):
        w=r.soul_counted(r.empty(),read(1000),100)
        w=r.soul_counted(w,read(500),200,refreshed=True)
        w=r.soul_counted(w,read(1500),300)
        self.assertEqual(w['samples'][-1][1],2000)
if __name__=='__main__':unittest.main()
