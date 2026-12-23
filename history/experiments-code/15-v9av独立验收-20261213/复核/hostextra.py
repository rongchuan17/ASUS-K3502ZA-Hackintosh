from pathlib import Path
import ast,sys,subprocess as sp
f=Path(__file__).resolve().parent; z=Path(sys.argv[1]); src,=(f.parents[1]/'07-增量诊断').glob('20261213-v9av-*/kernel-v9av')
tree=ast.parse((src/'verify_v9av_host.py').read_text())
code=next(ast.literal_eval(v.value) for v in tree.body if isinstance(v,ast.Assign) and getattr(v.targets[0],'id','')=='v9av_cross_engine_code')
code=code.split('    // Trigger Report-14')[0].replace('int main() {','int main(int argc, char **argv) {\n    scenario=argv[1][0];')
code=code.replace('static unsigned gNativeTimeoutCalls','static char scenario;\nstatic unsigned gNativeTimeoutCalls').replace('    ++gNativeTimeoutCalls;', '''    ++gNativeTimeoutCalls;
    if(scenario=='B') ASUSWakeEpochTrace::onBcsCsbObserve(12,0x234u,1u,gSimNs+2000000000ull);
    if(scenario=='C') ASUSWakeEpochTrace::onWakeStart(1,2,gSimNs+2000000000ull);
''')
code+=r"""
    int idx=1;
    if (scenario=='D' || scenario=='E') {
       *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 33 * 24)=194;
       *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 33 * 24)=193;
       gRetVals[33]=193;
    }
    if (scenario=='E') {idx=32; gRetVals[32]=19906; ASUSUiTimeoutDiag::owner=0x7777;}
    if (scenario=='F') ASUSWakeEpochTrace::onWakeStart(1,2,gSimNs-1000000000ull);
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias),idx);
    auto &s=ASUSWakeEpochTrace::state;
    if (scenario=='G') {
       ASUSWakeEpochTrace::onBcsCsbObserve(11,0x123,1,gSimNs+10);
       gSimNs+=100;
       ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias),2);
    }
    printf("case=%c native_calls=%u frozen=%u frozen_idx=%u timeout_count=%u\n",scenario,gNativeTimeoutCalls, ASUSWakeSourceTrace::bcsRecent.frozen, ASUSWakeSourceTrace::bcsRecent.faultIndex,s.wakeTimeoutCount);
    for(unsigned i=0;i<s.currentEpoch;i++){
      const auto &r=s.records[i];
      printf("epoch=%d start=%llu timeout=%llu idx=%d pending=%d first=%u fault=%u fault_ns=%llu\n",i+1,(unsigned long long)r.wakeStartNs,(unsigned long long)r.timeoutNs,(int)r.timeoutIdx,(int)r.pendingBcsIdx,r.firstBcsCsbIdx,r.faultBcsCsbIdx,(unsigned long long)r.faultBcsCsbNs);
    }
    return 0;
}
"""
(f/'wake-extra.cpp').write_text(code)
sp.run(['clang++','-std=c++17','-O1','-fsanitize=address,undefined','-I',src/'source',f/'wake-extra.cpp','-o',z/'wake-extra'],check=True)
for case in 'ABCDEFG':sp.run([z/'wake-extra',case],check=True)
