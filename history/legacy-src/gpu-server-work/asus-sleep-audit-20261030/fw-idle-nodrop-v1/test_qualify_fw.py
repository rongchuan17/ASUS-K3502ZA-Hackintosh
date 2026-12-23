import unittest
from qualify_fw import qualify

GOOD='debug.ngreen_asus_fw_drop: 0\ndebug.ngreen_asus_fw_route: 1\n'
def acc(n=0):return [{'xe-fw-leakdrops':n}]

class Tests(unittest.TestCase):
    def test_actual_mode(self):self.assertTrue(qualify(GOOD,acc())['qualified'])
    def test_arg_not_state(self):self.assertFalse(qualify('-ngreenrc6fwnodrop',acc())['qualified'])
    def test_enabled_but_zero_count(self):self.assertFalse(qualify(GOOD.replace('drop: 0','drop: 1'),acc())['qualified'])
    def test_route_missing(self):self.assertFalse(qualify(GOOD.replace('route: 1','route: 0'),acc())['qualified'])
    def test_counter_contradiction(self):self.assertFalse(qualify(GOOD,acc(1))['qualified'])
    def test_counter_boolean(self):self.assertFalse(qualify(GOOD,acc(False))['qualified'])
    def test_multiple(self):self.assertFalse(qualify(GOOD,acc()+acc())['qualified'])
    def test_missing(self):self.assertFalse(qualify(GOOD,[{}])['qualified'])
    def test_duplicate(self):self.assertFalse(qualify(GOOD+GOOD,acc())['qualified'])

if __name__=='__main__':unittest.main()
