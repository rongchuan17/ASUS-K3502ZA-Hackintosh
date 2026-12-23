import unittest,struct,plistlib
from pathlib import Path
from decode import decode,from_plist
fixture=(Path(__file__).parent/'host-fixture.bin').read_bytes()
class DecoderTests(unittest.TestCase):
 def test_simulated_valid_fixture(self):
  r=decode(fixture);self.assertTrue(r['qualification_checks_pass']);self.assertEqual(r['raw_first_returns'],'000000000000001f')
 def test_bad_header_length(self):
  for b in [fixture[:-1],b'FAIL'+fixture[4:]]:
   with self.assertRaises(ValueError):decode(b)
 def test_incomplete_hook_and_start_rejected(self):
  for pos,value in [(16,1),(20,0),(24,0),(32,0),(36,0),(40,0)]:
   b=bytearray(fixture);struct.pack_into('<I',b,pos,value)
   try:r=decode(b)
   except ValueError:continue
   self.assertFalse(r['qualification_checks_pass'])
 def test_incomplete_record(self):
  b=bytearray(fixture);struct.pack_into('<I',b,64,1);self.assertFalse(decode(b)['qualification_checks_pass'])
 def test_wrong_offset_byte_reserved(self):
  for pos,value in [(68,0xaf),(72,256),(76,1),(44,1)]:
   b=bytearray(fixture);struct.pack_into('<I',b,pos,value)
   with self.assertRaises(ValueError):decode(b)
 def test_receiver_mismatch(self):
  b=bytearray(fixture);struct.pack_into('<Q',b,80,0x9999);self.assertFalse(decode(b)['qualification_checks_pass'])
 def test_zero_is_data_not_success(self):
  b=bytearray(fixture)
  for i in range(8):struct.pack_into('<I',b,64+i*24+8,0)
  self.assertEqual(decode(b)['raw_first_returns'],'0000000000000000');self.assertIn('not an atomic',decode(b)['warning'])
 def test_property_absent_or_duplicate_rejected(self):
  for d in [{},[{'asus-rtc-start-observer-v1':fixture}]*2]:
   with self.assertRaises(ValueError):from_plist(plistlib.dumps(d))
 def test_plist_roundtrip(self):
  self.assertEqual(from_plist(plistlib.dumps({'asus-rtc-start-observer-v1':fixture})),fixture)
if __name__=='__main__':unittest.main()
