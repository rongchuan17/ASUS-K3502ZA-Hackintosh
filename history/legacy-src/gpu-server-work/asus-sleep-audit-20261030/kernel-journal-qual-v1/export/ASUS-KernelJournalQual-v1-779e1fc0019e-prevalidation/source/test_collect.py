import unittest
from pathlib import Path
import json
from collect_writer import parse_metadata

case=json.loads(Path('case.json').read_text())['case_uuid'];boot='5CC68C85-30E8-465D-A825-05097AF43ACA'
descriptor=Path('checks/proof-host-mock-only.bin').read_bytes()[8:72]
text=f'''"CaseUUID" = "{case}"
"BootUUID" = "{boot}"
"Build" = "kernel-owned-startup-v1"
"Ready" = Yes
"PMHooksInstalled" = No
"Descriptor" = <{descriptor.hex()}>
"PhysicalAddress" = 33554432
"RawSegmentLength" = 4096
'''
class Metadata(unittest.TestCase):
    def test_valid(self):self.assertEqual(parse_metadata(text,case,boot)[0],descriptor)
    def test_reject_old_case_boot_not_ready_bad_descriptor_and_different_address(self):
        for bad in [text.replace(boot,'11111111-1111-4111-8111-111111111111'),text.replace(case,'11111111-1111-4111-8111-111111111111'),
                    text.replace('"Ready" = Yes','"Ready" = No'),text.replace('"PMHooksInstalled" = No','"PMHooksInstalled" = Yes'),
                    text.replace('33554432','33558528'),text.replace(descriptor.hex(),descriptor[:-1].hex()),text+f'"BootUUID" = "{boot}"\n']:
            with self.assertRaises(ValueError):parse_metadata(bad,case,boot)
if __name__=='__main__':unittest.main(verbosity=2)
