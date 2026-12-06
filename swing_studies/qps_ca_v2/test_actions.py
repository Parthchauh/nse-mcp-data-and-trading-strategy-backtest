import unittest
from actions import Terms,parent_legs,combine_legs

class CompoundTests(unittest.TestCase):
    def test_split_and_bonus(self):
        split,bonus=parent_legs("Bonus 1:1 / Face Value Split From Rs 10 To Re 2")
        t=Terms(split*bonus)
        self.assertEqual(t.holdings(11),(110,0,0,0))
        self.assertEqual(t.reference(11000),1100)
    def test_bonus_and_rights(self):
        t=combine_legs(bonus=1,rights=.25,rights_basis="post_bonus",subscription=20)
        self.assertEqual(t.holdings(10,True),(25,-100,0,0))
        self.assertEqual(t.holdings(10,False),(20,0,0,5))
        self.assertEqual(25*t.reference(100)-100,1000)
    def test_split_and_demerger(self):
        t=combine_legs(split=5,child_ratio=.2,child_basis="post_split",child_price=25)
        self.assertEqual(t.holdings(10),(50,0,250,0))
        self.assertEqual(50*t.reference(100)+250,1000)
    def test_missing_child_value(self):
        with self.assertRaises(ValueError):
            combine_legs(split=2,child_ratio=1)
    def test_debenture(self):
        self.assertEqual(parent_legs("Scheme of arrangement - Bonus Debentures 1:1"),(1,1))
if __name__=="__main__": unittest.main()
