"""Exercise startup gates and descriptor/config transaction in an isolated temporary USB substitute."""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import plistlib
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import collect_startup as c
import decode as d
from test_decode import E,record

P=Path(__file__).resolve().parent
CASE=json.loads((P/'case.json').read_text())
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'project';self.volume=Path(self.temp.name)/'usb'
        (self.root/'checks').mkdir(parents=True);self.volume.mkdir();self.calls=[];self.fail=None
        self.inp=(P/'checks/host-input.bin').read_bytes();self.page=self.inp[64:]+record(1,1)+bytes(4096-160)
        self.status=[3,48,255,0,1,1,0,0,1,0,0,0]
        self.original=plistlib.dumps({'NVRAM':{'Add':{'7C436110-AB2A-4BBB-A880-FE41995C9F82':{'boot-args':'-v'}}}})
        self.candidate=plistlib.dumps({'NVRAM':{'Add':{'7C436110-AB2A-4BBB-A880-FE41995C9F82':{'boot-args':'-v -asusstagejournal'}}}})
        self.ng='OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen';self.new='OC/Kexts/ASUSStageJournal.kext/Contents/MacOS/ASUSStageJournal'
        for base in (self.root/'backup/EFI',self.volume/'EFI'):
            (base/'OC').mkdir(parents=True);(base/'OC/config.plist').write_bytes(self.original)
            target=base/self.ng;target.parent.mkdir(parents=True);target.write_bytes(b'mock-baseline-ng')
        self.baseline=c.files(self.root/'backup/EFI')
        (self.volume/'EFI/OC/config.plist').write_bytes(self.candidate)
        target=self.volume/'EFI'/self.new;target.parent.mkdir(parents=True);target.write_bytes(b'mock-stage-module')
        self.manifest={'partition_uuid':'mock-partition','native_kernel_uuid':'1291D44A-C0CD-3AC7-A9E4-CA2749B33959',
                       'module_uuid':'mock-new-uuid','baseline_ng_uuid':'784060C7-220C-3635-81E9-9C359651EDD8',
                       'candidate_config_sha256':hashlib.sha256(self.candidate).hexdigest(),
                       'baseline_config_sha256':hashlib.sha256(self.original).hexdigest(),
                       'new_kext_files':{self.new:c.digest(target)}}
        for name,data in [('case.json',CASE),('candidate-manifest.json',self.manifest),('checks/baseline.json',{'efi_manifest':self.baseline})]:
            (self.root/name).write_text(json.dumps(data))
        self.registry='\n'.join(['"Build" = "stage-journal-v3"','"CaseUUID" = "'+CASE['case_uuid']+'"',
            '"BootUUID" = "'+E['boot_uuid']+'"','"PageReady" = Yes','"Input" = <'+self.inp.hex()+'>',
            '"PhysicalAddress" = 33554432','"RawSegmentLength" = 4096'])
        self.props='\n'.join(['"asus-bcs-build" = "v9-bcs-legacy-optin"','"asus-bcs-legacy-route" = Yes',
            '"asus-sleepdiag-nvramfix-state" = "applied"','"asus-d13tc2-state" = "applied-21-sites"',
            '"asus-ui-timeout-installed" = Yes','"asus-ui-timeout-build" = "ui-timeout-v1-on-v9"'])
        self.loaded='\n'.join(['org.asus.sleep.StageJournal mock-new-uuid','com.StezzaPilot.NootedGreen 784060C7-220C-3635-81E9-9C359651EDD8',
            'as.vit9696.Lilu 38ACFA46-F60C-3795-B868-EF32F98C78ED','com.apple.driver.AppleRTC 0774141D-5C4D-3358-9664-E597F882147A',
            'com.apple.driver.AppleACPIPlatform 3426DAF3-5DEF-398B-A83C-6CA92D3E1689'])
    def command(self,args):
        self.calls.append(args);key=args[-1]
        if args[0].endswith('/sysctl'):
            return {'kern.bootsessionuuid':E['boot_uuid'],'kern.uuid':self.manifest['native_kernel_uuid'],
                    'debug.asus_stage_preflight':'1','kern.bootargs':'-v -asusstagejournal'}[key]
        if args[0].endswith('/kmutil'):return self.loaded
        if args[0].endswith('/ioreg'):return self.registry if 'ASUSStageJournal' in args else self.props
        raise AssertionError(args)
    def raw(self,args):
        self.calls.append(args)
        return struct.pack('<12I',*self.status) if args[-1]=='debug.asus_stage_status' else self.page
    def run_collector(self,*args):
        with patch.object(c,'ROOT',self.root),patch.object(c,'VOLUME',self.volume),patch.object(c,'verify_volume',return_value='mock'),\
             patch.object(c,'command',side_effect=self.command),patch.object(c,'raw_command',side_effect=self.raw),\
             patch.object(sys,'argv',['collect_startup.py',*args]),contextlib.redirect_stdout(io.StringIO()):c.main()
        self.assertFalse(any('-w' in a for a in self.calls))
    def test_default_only_local_receipt(self):
        before=c.files(self.volume);self.run_collector();self.assertEqual(before,c.files(self.volume))
        receipt=json.loads((self.root/'checks/startup-precheck.json').read_text());self.assertTrue(receipt['unarmed']);self.assertFalse(receipt['applied'])
    def test_apply_requires_function_confirmation(self):
        before=c.files(self.volume)
        with self.assertRaises(ValueError):self.run_collector('--apply')
        self.assertEqual(before,c.files(self.volume))
    def test_exact_input_save_and_config_restore(self):
        self.run_collector('--apply','--functions-confirmed')
        self.assertEqual((self.volume/CASE['input_file']).read_bytes(),self.inp)
        self.assertEqual((self.volume/'EFI/OC/config.plist').read_bytes(),self.original)
        self.assertTrue((self.volume/'EFI'/self.new).is_file());self.assertTrue((self.root/'latest-qualification.txt').is_file())
    def test_reject_armed_or_mapping_failure(self):
        for field,value in [(2,127),(3,4),(5,0),(6,1),(7,1),(9,1),(10,1),(11,5)]:
            original=self.status[field];self.status[field]=value
            with self.assertRaises(ValueError):self.run_collector()
            self.status[field]=original
        self.assertFalse((self.volume/CASE['input_file']).exists())
    def test_pristine_page_required(self):
        self.page=self.page[:160]+record(2,2)+bytes(4096-240)
        with self.assertRaises(ValueError):self.run_collector()
    def test_lilu_and_marker_drift(self):
        old=self.loaded;self.loaded=self.loaded.replace('38ACFA46','00000000')
        with self.assertRaises(ValueError):self.run_collector()
        self.loaded=old;self.props=self.props.replace('applied-21-sites','wrong')
        with self.assertRaises(ValueError):self.run_collector()
    def test_wrong_boot_and_case_output_preserved(self):
        old=self.registry;self.registry=self.registry.replace(E['boot_uuid'],'00000000-0000-0000-0000-000000000001')
        with self.assertRaises(ValueError):self.run_collector()
        self.registry=old;(self.volume/CASE['input_file']).write_bytes(b'old evidence')
        with self.assertRaises(ValueError):self.run_collector('--apply','--functions-confirmed')
        self.assertEqual((self.volume/CASE['input_file']).read_bytes(),b'old evidence')
    def test_unrelated_efi_drift(self):
        (self.volume/'EFI'/self.ng).write_bytes(b'changed')
        with self.assertRaises(ValueError):self.run_collector('--apply','--functions-confirmed')
        self.assertEqual((self.volume/'EFI/OC/config.plist').read_bytes(),self.candidate)
if __name__=='__main__':unittest.main()
