"""Run the actual sanitized client only against an in-process loopback oracle."""
from pathlib import Path
import hashlib,json,os,socket,stat,struct,subprocess,tempfile,threading

ROOT=Path(__file__).resolve().parent
CLIENT=ROOT/'kdp-ro-host-asan'
ALLOWED={0,2,3,7,20}
CASES=[]

class Server:
    def __init__(self,mode):
        self.mode=mode;self.error=None;self.packets=[];self.reply_port=None;self.exception_port=None
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1',0));self.sock.settimeout(.05)
        self.port=self.sock.getsockname()[1];self.done=threading.Event();self.seen={}
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def response(self,cmd,seq,key,payload):
        return struct.pack('<BBHI',cmd|0x80,seq,8+len(payload),key)+payload
    def run(self):
        try:
            while not self.done.is_set():
                try:data,source=self.sock.recvfrom(4096)
                except socket.timeout:continue
                cmd,seq,length,key=struct.unpack('<BBHI',data[:8])
                assert cmd in ALLOWED and cmd<128 and length==len(data)
                self.packets.append(data)
                ordinal=self.seen.get(cmd,0);self.seen[cmd]=ordinal+1
                if cmd==0:
                    assert seq==0 and len(data)==13 and data[12:]==b'\0' and key!=0
                    self.reply_port,self.exception_port=struct.unpack('!HH',data[8:12])
                    assert self.reply_port==source[1] and self.exception_port!=self.reply_port
                    payload=struct.pack('<I',1 if self.mode=='already-connected' else 0)
                elif cmd==3:
                    assert len(data)==8
                    if self.mode=='timeout':continue
                    if self.mode=='retry' and ordinal==0:continue
                    payload=struct.pack('<4I',11 if self.mode=='version11' else 12,1,0x11223344,0x55667788)
                elif cmd==2:
                    assert len(data)==8
                    payload=struct.pack('<3I',0xF,7 if self.mode=='wrong-arch' else 0x01000007,3)
                elif cmd==7:
                    assert len(data)==16 and struct.unpack('<2I',data[8:])==(0,4)
                    payload=struct.pack('<I',3) if self.mode=='register-error' else struct.pack('<I',0)+bytes(range(168))
                    if self.mode=='short-registers':payload=payload[:-1]
                elif cmd==20:
                    assert len(data)==20
                    address,count=struct.unpack('<QI',data[8:]);assert 1<=count<=1024
                    body=bytes((address+i)&255 for i in range(count))
                    payload=struct.pack('<I',4)+body[:7] if self.mode=='partial-memory' else struct.pack('<I',0)+body
                packet=self.response(cmd,seq,key,payload)
                if self.mode=='async' and cmd==3:
                    notice=struct.pack('<BBHII4I',13,0,28,0,1,0,6,0,0)
                    self.sock.sendto(notice,('127.0.0.1',self.exception_port));continue
                if self.mode=='bad-before-good' and cmd==3 and ordinal==0:
                    bad=[packet[:3],self.response(cmd,(seq-1)&255,key,payload),
                         self.response(cmd,seq,key^1,payload),self.response(2,seq,key,payload),
                         bytes([cmd])+packet[1:],packet[:2]+struct.pack('<H',23)+packet[4:],
                         struct.pack('<BBHI',cmd|0x80,seq,2048,key)+b'x'*2040]
                    for item in bad:self.sock.sendto(item,('127.0.0.1',self.reply_port))
                    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as wrong:
                        wrong.sendto(packet,('127.0.0.1',self.reply_port))
                self.sock.sendto(packet,('127.0.0.1',self.reply_port))
        except BaseException as error:self.error=repr(error)
    def close(self):
        self.done.set();self.thread.join(timeout=2);self.sock.close()
        assert not self.thread.is_alive() and self.error is None,self.error
        assert all(p[0] in ALLOWED for p in self.packets)

def run_case(mode,extra=(),expected=0):
    server=Server(mode)
    with tempfile.TemporaryDirectory(prefix='kdp-mock-') as temporary:
        output=Path(temporary)/'new'
        argv=[str(CLIENT),'--target','127.0.0.1','--already-stopped','--out',str(output),
              '--test-peer-port',str(server.port),'--timeout-ms','40','--attempts','2',*extra]
        p=subprocess.run(argv,capture_output=True,text=True,timeout=8)
        server.close()
        assert p.returncode==expected,(mode,p.returncode,p.stderr)
        assert not any(s in p.stderr for s in ['AddressSanitizer','runtime error:']),(mode,p.stderr)
        result=json.loads((output/'summary.json').read_text())
        assert result['disconnect_sent'] is False and result['resume_sent'] is False
        assert stat.S_IMODE(output.stat().st_mode)==0o700
        for f in output.iterdir():assert stat.S_IMODE(f.stat().st_mode)==0o600
        files={f.name:f.read_bytes() for f in output.iterdir()}
        CASES.append({'case':mode,'returncode':p.returncode,'summary':result,
                      'outgoing_commands':[b[0] for b in server.packets],
                      'file_bytes':{n:len(b) for n,b in files.items()}})
        return result,files,server.packets

r,files,_=run_case('success',['--registers','--memory-address','0xffffff8001234567','--memory-length','1100'])
assert r['success'] and r['registers_saved']==168 and r['memory_saved']==1100
assert files['registers.bin']==bytes(range(168))
assert files['memory.bin']==bytes((0x67+i)&255 for i in range(1100))
r,_,_=run_case('bad-before-good');assert r['success'] and r['rejected_packets']>=7
r,_,packets=run_case('retry');versions=[p for p in packets if p[0]==3];assert len(versions)==2 and versions[0]==versions[1]
r,_,_=run_case('timeout',expected=3);assert r['failure']=='request_timeout' and r['target_session_may_exist']
r,_,packets=run_case('already-connected',expected=3);assert r['remote_error']==1 and len(packets)==1
r,_,packets=run_case('version11',expected=3);assert r['failure']=='only_protocol_version_12_qualified_by_this_codec' and all(p[0]!=2 for p in packets)
r,_,_=run_case('wrong-arch',expected=3);assert r['failure']=='only_x86_64_target_supported'
r,files,_=run_case('partial-memory',['--memory-address','0xffffff8000000040','--memory-length','20'],3)
assert not r['success'] and r['remote_error']==4 and r['memory_saved']==7 and len(files['memory.bin'])==7
r,files,_=run_case('register-error',['--registers'],3);assert r['remote_error']==3 and files['registers.bin']==b''
r,_,_=run_case('short-registers',['--registers'],3);assert r['failure']=='request_timeout' and r['registers_saved']==0
r,_,_=run_case('async',expected=3);assert r['failure']=='async_notifications_not_supported_initial_halt_only'

with tempfile.TemporaryDirectory(prefix='kdp-args-') as temporary:
    output=Path(temporary)/'unused'
    invalid=[[],['--target','127.0.0.1','--out',str(output)],
             ['--target','127.0.0.1','--already-stopped','--out',str(output),'--memory-length','1'],
             ['--target','127.0.0.1','--already-stopped','--out',str(output),'--memory-address','-1','--memory-length','1'],
             ['--target','127.0.0.1','--already-stopped','--out',str(output),'--memory-address','18446744073709551615','--memory-length','2'],
             ['--target','127.0.0.1','--already-stopped','--out',str(output),'--memory-address','1','--memory-length','65537'],
             ['--target','192.0.2.1','--already-stopped','--out',str(output),'--test-peer-port','12345']]
    for args in invalid:
        p=subprocess.run([str(CLIENT),*args],capture_output=True,text=True,timeout=3)
        assert p.returncode==2 and not output.exists(),(args,p.returncode)
    output.mkdir();marker=output/'keep';marker.write_text('unchanged')
    p=subprocess.run([str(CLIENT),'--target','127.0.0.1','--already-stopped','--out',str(output)],capture_output=True,text=True,timeout=3)
    assert p.returncode==2 and list(output.iterdir())==[marker] and marker.read_text()=='unchanged'
    CASES.append({'case':'invalid_cli_and_existing_output','variants':len(invalid)+1,'network_server_used':False})

for arg in ['--help','--selftest']:
    p=subprocess.run([str(CLIENT),arg],capture_output=True,text=True,timeout=3)
    assert p.returncode==0 and not p.stderr
    if arg=='--selftest':assert json.loads(p.stdout)['selftest_passed']
    CASES.append({'case':arg,'returncode':0,'network_server_used':False,'stdout':p.stdout})

result={'all_passed':True,'cases':CASES,'case_count':len(CASES),
        'ASan_UBSan':True,'network_scope':'127.0.0.1 mock only',
        'real_target_connection_attempted':False,'ARM_executed':False,
        'source_sha256':{n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ['kdp_ro.c','kdp_wire.h','test_mock.py']}}
(ROOT/'mock-result.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'all_passed':True,'case_count':len(CASES),'real_target_connection_attempted':False}))
