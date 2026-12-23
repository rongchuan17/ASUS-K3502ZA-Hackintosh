"""Compile archived host fixtures against the exact v24 and v9ar source, with mocked hardware only.
Run with python3. Writes ephemeral build products only. FAIL labels describe policy mismatches."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, re
D=Path(__file__).resolve().parents[2]/'07-增量诊断'
def pick(p):
    x,=D.glob(p)
    return x
v=pick('20261213-*黑场保持修复-v2/source')
a=pick('20261212-v9ar-四*/source')
old=pick('20261211-1446-*/test_v9al_fixes.cpp').read_text().replace('"source/ASUS','"ASUS').split('int main() {')[0]
def segment(path,begin,end):
    return pick(path).read_text().split(begin,1)[1].split(end,1)[0]
def body(src,start):
    i=src.index(start)
    return src[i:src.index('\n}\n',i)+3]
def test(label,src,code,expect=0,include=''):
    with TemporaryDirectory() as name:
        tmp=Path(name)
        (tmp/'bcs-body.inc').write_text(include)
        f=tmp/'main.cpp'
        f.write_text(code)
        exe=tmp/'test'
        subprocess.run(['clang++','-std=c++17','-O1','-g','-fsanitize=address,undefined','-fno-sanitize-recover=all','-Wno-multichar','-I',str(src),'-I',str(src.parent),str(f),'-o',str(exe)],check=True)
        p=subprocess.run([str(exe)],capture_output=True,text=True)
        print(label,'exit',p.returncode,flush=True)
        print(p.stdout+p.stderr,flush=True)
        assert p.returncode==expect and not p.stderr
test('v24 shutdown',v,(v.parent/'test_shutdown_console_fix_v2.cpp').read_text())
for label,s in [('v24',v),('v9ar',a)]:
    k=(s/'kern_gen11.cpp').read_text()
    test(label+' reset and boot ACK',s,pick('20261212-1218*/boundaries.cpp').read_text(),7 if s==v else 0,body(k,'static bool asusBcsOriginalReset(void *ring, void *ctx) {'))
    script='20261212-1505*/edge_checks.py' if s==v else '20261212-v9ar-四*/edge_checks.py'
    fixture=segment(script,"harness+=r'''","'''\nwith TemporaryDirectory").replace("'''+idle+r'''",body(k,'static inline bool xeEngIdle('))
    test(label+' scheduling and idle',s,old+fixture)
    identity=segment('20261212-v9ar-四*/verify_wait_identity.py',"source+=r'''","'''\nreport=")
    test(label+' CSB retry identity',s,old+identity,2 if s==v else 0)
    f='20261212-v9ao后*/check_csb.py'
    code=segment(f,"prefix=r'''","'''\nsuffix=")+k[k.index('static bool xeCsbEventoInvalido('):k.index('// v9k (XE-SINGLE-EL)')]+segment(f,"suffix=r'''","'''\nwith TemporaryDirectory")
    test(label+' CSB trace freeze',s,code,2 if s==v else 0)
    # No real timer, registers or I/O. Each simulated poll counts as one deadline.
    poll=body(k,'bool Gen11::pollRegister(').replace('Gen11::','')
    fallback=body(k,'bool Gen11::forceWakeWaitAckFallback(').replace('Gen11::','')
    assert k.count('if ((ackNow & mask) == ack_exp) continue;')==2
    constants='\n'.join(re.findall(r'constexpr uint32_t FORCEWAKE_(?:KERNEL_FALLBACK|ACK_TIMEOUT_MS) = .*?;', (s/'kern_gen11.hpp').read_text()))
    mock=r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
struct C {int framecont=0;} c,*callback=&c;
static unsigned polls=0,tick=0,kMillisecondScale=1,delay=0,mode=0;
void clock_interval_to_deadline(unsigned n,unsigned,uint64_t*d){++polls;tick=0;*d=n;}
void clock_get_uptime(uint64_t *t){*t=tick++;}
unsigned wrapReadRegister32(int,unsigned){return mode==1?~0u:mode==2?(polls%2?0u:32768u):0u;}
void wrapWriteRegister32(int,unsigned,unsigned){}
unsigned fw_set(unsigned v){return v;}
unsigned fw_clear(unsigned v){return v;}
void IODelay(unsigned d){delay+=d;}
"""
    test(label+' runtime ACK',s,mock+constants+poll+fallback+r"""
int main(){
 mode=1;
 bool p=pollRegister(0,2,2,50),f=forceWakeWaitAckFallback(0,0,2,2);
 printf("all-ones: poll=%d fallback=%d\n",p,f);
 assert(p&&f);
 polls=delay=0;mode=2;
 bool r=forceWakeWaitAckFallback(0,0,2,2);
 printf("alternating fallback-bit opposite to each poll: ack=%d fallback polls=%u nominal budget=%u ms delays=%u us\n",r,polls,polls*FORCEWAKE_ACK_TIMEOUT_MS,delay);
 assert(!r && polls==20);
}
""")
