import json,unittest
from decode import decode,RTC_UUID,KERNEL_UUID

BOOT='F25B4CED-8FCF-4EFA-8CDE-D32ED146E59F'
def row(message='RTC: registered tracepoint handler 0x00000000 0x0000001f',**kw):
    r=dict(eventMessage=message,bootUUID=BOOT,senderImageUUID=RTC_UUID,processImageUUID=KERNEL_UUID,processID=0,timestamp='2026-10-31 19:23:52.000000+0800');r.update(kw);return json.dumps(r)

class Tests(unittest.TestCase):
    def test_phase_order(self): self.assertEqual(decode(row(),BOOT)['raw_b0_b7'],'000000000000001f')
    def test_full_byte_order(self): self.assertEqual(decode(row('RTC: registered tracepoint handler 0x01020304 0xa1b2c3d4'),BOOT)['raw_b0_b7'],'01020304a1b2c3d4')
    def test_zero_valid(self): self.assertTrue(decode(row('RTC: registered tracepoint handler 0x00000000 0x00000000'),BOOT)['channel_qualified'])
    def test_wrong_boot(self): self.assertFalse(decode(row(bootUUID='OTHER'),BOOT)['channel_qualified'])
    def test_wrong_sender(self): self.assertFalse(decode(row(senderImageUUID=KERNEL_UUID),BOOT)['channel_qualified'])
    def test_wrong_kernel(self): self.assertFalse(decode(row(processImageUUID=RTC_UUID),BOOT)['channel_qualified'])
    def test_not_kernel_process(self): self.assertFalse(decode(row(processID=123),BOOT)['channel_qualified'])
    def test_duplicates_stop(self): self.assertFalse(decode(row()+'\n'+row(),BOOT)['channel_qualified'])
    def test_private_or_truncated(self): self.assertFalse(decode(row('RTC: registered tracepoint handler <private> 0x00000000'),BOOT)['channel_qualified'])
    def test_no_message(self): self.assertFalse(decode('{}',BOOT)['channel_qualified'])
    def test_bad_json(self): self.assertFalse(decode(row()+'\n{',BOOT)['channel_qualified'])
    def test_log_statistics_ignored(self): self.assertTrue(decode(row()+'\n'+json.dumps({'finished':True}),BOOT)['channel_qualified'])

if __name__=='__main__': unittest.main()
