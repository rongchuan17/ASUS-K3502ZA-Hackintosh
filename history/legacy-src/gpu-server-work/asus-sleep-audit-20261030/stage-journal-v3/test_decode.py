import json
from pathlib import Path
import struct
import unittest
import uuid
import zlib
import decode as d

P=Path(__file__).resolve().parent
C=json.loads((P/'case.json').read_text())
E={'case_uuid':C['case_uuid'],'boot_uuid':'01020304-0506-0708-090a-0b0c0d0e0f10',
   'generation_uuid':'100f0e0d-0c0b-0a09-0807-060504030201'}
IDS=tuple(uuid.UUID(E[k]).bytes for k in ('case_uuid','boot_uuid','generation_uuid'))
def commit(body):
    crc=zlib.crc32(body);return body+struct.pack('<II',crc,crc^0xffffffff)
def record(seq,event,state=d.UNKNOWN,aux=0,ids=IDS):return commit(struct.pack('<16s16s16sQIIQ',*ids,seq,event,state,aux))
def page(events):
    h=commit(struct.pack('<8sII16s16s16sII',b'ASJRN003',3,80,*IDS,80,50))
    b=h+b''.join(record(i,*v) for i,v in enumerate(events,1));return b+bytes(4096-len(b))
S3=[(1,),(2,),(10,),(20,3),(21,3,31),(22,3,31),(30,3),(40,3,0x2400),(70,3)]
class Tests(unittest.TestCase):
    def test_c_roundtrip(self):
        inp=(P/'checks/host-input.bin').read_bytes();p=(P/'checks/host-page.bin').read_bytes();r=(P/'checks/host-report.bin').read_bytes()
        self.assertEqual(d.input_valid(inp,E),0x2000000)
        result=d.decode_report(r,E,inp)['journal'];self.assertEqual(len(result['records']),9)
        self.assertTrue(result['native_stack_restore_can_explain_skipped_inner_returns'])
        self.assertTrue(result['lowlevel_return_recorded']);self.assertEqual(p,page(S3))
    def test_normal_and_s0(self):
        s=[(1,),(2,),(10,),(20,3),(21,3,31),(22,3,31),(30,3),(40,3,0x2400),(41,3,0),(31,3,0),(60,3),(70,3)]
        result=d.decode_page(page(s),E);self.assertEqual(result['stop_reason'],'empty_tail');self.assertFalse(result['native_stack_restore_can_explain_skipped_inner_returns'])
        s=[(1,),(2,),(11,),(20,0),(21,0,31),(22,0,31),(60,0),(71,0)]
        self.assertTrue(d.decode_page(page(s),E)['lowlevel_return_recorded'])
    def test_actual_c_flush_order_power_cuts(self):
        snapshots=(P/'checks/host-flush-snapshots.bin').read_bytes()
        self.assertEqual(len(snapshots),20*4096)
        with self.assertRaises(ValueError):d.decode_page(snapshots[:4096],E)
        for i in range(1,20):
            result=d.decode_page(snapshots[i*4096:(i+1)*4096],E)
            self.assertEqual(len(result['records']),(i-1)//2)
            self.assertEqual(result['lowlevel_return_recorded'],i==19)
    def test_extended_and_errors(self):
        s=[(1,),(2,),(10,),(20,3),(21,3,31),(22,3,31),(50,3),(52,3,0x24),(70,3)]
        self.assertTrue(d.decode_page(page(s),E)['lowlevel_return_recorded'])
        s=[(1,),(2,),(10,),(20,3),(60,3),(70,3)]
        self.assertTrue(d.decode_page(page(s),E)['lowlevel_return_recorded'])
    def test_truncated_or_bit_torn_tail(self):
        p=page(S3)
        for n in range(80):
            b=p[:80+8*80]+p[80+8*80:80+8*80+n]+bytes(4096-(80+8*80+n))
            self.assertFalse(d.decode_page(b,E)['lowlevel_return_recorded'])
        for at in range(80):
            for bit in range(8):
                b=bytearray(p);b[80+8*80+at]^=1<<bit
                self.assertFalse(d.decode_page(bytes(b),E)['lowlevel_return_recorded'])
    def test_identity_sequence_and_header(self):
        p=page(S3)
        for at in range(80):
            b=bytearray(p);b[at]^=1
            with self.assertRaises(ValueError):d.decode_page(bytes(b),E)
        ids=(IDS[0],uuid.uuid4().bytes,IDS[2]);b=bytearray(p);b[720:800]=record(9,70,3,ids=ids)
        self.assertEqual(d.decode_page(bytes(b),E)['stop_reason'],'record_identity_mismatch')
        b[720:800]=record(10,70,3);self.assertEqual(d.decode_page(bytes(b),E)['stop_reason'],'noncontiguous_sequence')
    def test_impossible_events_fail_before_success(self):
        for s in [[(1,),(2,),(11,),(20,0),(30,0),(71,0)],[(1,),(2,),(10,),(20,3),(70,0)],
                  [(1,),(2,),(10,),(20,3),(30,3),(51,3),(70,3)],[(1,),(2,),(3,),(10,)]]:
            result=d.decode_page(page(s),E);self.assertEqual(result['stop_reason'],'invalid_event_transition');self.assertFalse(result['lowlevel_return_recorded'])
    def test_fault_and_old_tail(self):
        s=[(1,),(2,),(255,d.UNKNOWN,1),(10,),(70,3)]
        r=d.decode_page(page(s),E);self.assertTrue(r['writer_fault_recorded']);self.assertFalse(r['lowlevel_return_recorded'])
        p=bytearray(page([(1,)]));p[160:240]=record(2,2,ids=(uuid.uuid4().bytes,IDS[1],IDS[2]))
        self.assertEqual(d.decode_page(bytes(p),E)['stop_reason'],'record_identity_mismatch')
    def test_report_tampering(self):
        inp=(P/'checks/host-input.bin').read_bytes();r=(P/'checks/host-report.bin').read_bytes()
        for i in range(len(r)):
            b=bytearray(r);b[i]^=1
            with self.assertRaises(ValueError):d.decode_report(bytes(b),E,inp)
if __name__=='__main__':unittest.main()
