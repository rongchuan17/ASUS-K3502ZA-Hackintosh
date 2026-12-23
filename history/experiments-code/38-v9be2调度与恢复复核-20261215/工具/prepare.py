from pathlib import Path
import subprocess as sp,json,hashlib,difflib,shutil,sys
root=Path(__file__).resolve().parents[1];t=root/'工具';a=root/'证据'
ref=next(root.parent.glob('26-v9be系统级*/候选/kernel-v9be2'))
lab=root/'候选/kernel-post38'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
def check(b,m):
 if not b:raise ValueError(m)
def sub(s,x,y):
 check(s.count(x)==1,x);return s.replace(x,y)
def build():
 check(tree(ref/'source')==json.loads((ref/'candidate-build/source-manifest-after.json').read_text()),'base')
 check(not lab.exists(),'preserve')
 f='kern_gen11.cpp'
 original=s=(ref/'source'/f).read_text()
 s=sub(s,'v9be2-rcs-bounded-restore','v9be2-post38')
 s=sub(s,'extern uint32_t gRecPostResetAwaitKind;\nstatic inline void xeRecNoteRcsCsbComplete(void *that);','static uint64_t gRecPostTicket = 0;\nstatic inline void xeRecNoteRcsCsbComplete(void *,uint64_t,uint32_t,bool);')
 key='static void xeCsbA2I(void *that, const uint32_t *e) {'
 s=sub(s,key,key+'''
    // Capture before native work, never consume an observation armed during this call.
    const uint64_t ticket = __atomic_load_n(&gRecPostTicket,__ATOMIC_ACQUIRE);''')
 for event in ('patched','e'):
  j=s.index('FunctionCast(xeCsbA2I, gOrgCsbA2I)(that, '+event+');')
  end=s.index('}',s.index('xeRecNoteRcsCsbComplete(that);',j))+1
  line=s[j:s.index('\n',j)]
  s=s[:j]+(('const uint32_t effective = (ticket && e) ? e[0] : 0u;\n    ' if event=='e' else ''))+line+'\n    if (__builtin_expect(ticket != 0u,0)) xeRecNoteRcsCsbComplete(that,ticket,'+('0u,true' if event=='patched' else 'effective,false')+');'+s[end:]
 s=sub(s,'uint32_t gRecPostResetAwaitKind = 0;\nuint64_t gRecPostResetDoneNs = 0;','')
 j=s.index('static inline void xeRecNoteRcsCsbComplete(void *that) {')
 s=s[:j]+(t/'post.inc').read_text()+s[s.index('// Called under gFwGraceLock.',j):]
 s=sub(s,'__atomic_load_n(&gRecPostResetAwaitKind, __ATOMIC_RELAXED)','xeRecCurrentKind()')
 key='bool rcsIs801 = false;'
 s=sub(s,key,'''const uint64_t postSerial = (own == 0 && !kick) ? xeRecStartObservation() : 0ull;
    '''+key)
 j=s.index('ASUSRcsResetWa::armPostResetAwait(gDiag801, rcsIs801, resetDoneNs);')
 s=s[:j]+'''xeRecArmObservation(postSerial,true,rcsIs801,resetDoneNs);
            '''+s[s.index('__atomic_fetch_add(&gRecRcsResetOk',j):]
 s=sub(s,'ASUSRcsResetWa::recordResetOutcome(gDiag801,','if (!ret || !gdrst) xeRecArmObservation(postSerial,false,rcsIs801,0ull);\n        ASUSRcsResetWa::recordResetOutcome(gDiag801,')
 key='__atomic_fetch_add(&gRecPendResubmits, 1u, __ATOMIC_RELAXED);'
 s=sub(s,key,key+'\n    __atomic_fetch_add(&gRecExtraByEngine[engine],1u,__ATOMIC_RELAXED);')
 s=sub(s,'diagRec.did = did; diagRec.exDid','__atomic_store_n(&gRecRawActions,did,__ATOMIC_RELAXED);\n    diagRec.did = did; diagRec.exDid')
 key='pub32("xe-rec-801-post-cb-latency-us",'
 values=[('wait','Wait'),('patched','Patched'),('other','Other'),('stale','Stale'),('dropped','Dropped'),('replaced','Replaced')]
 props=[('post-'+name,'gRecPost'+v) for name,v in values]+[('extra-'+name,'gRecExtraByEngine['+str(i)+']') for i,name in enumerate(['rcs','ccs','bcs','vcs0','vcs2','vecs'])]+[('last-actions','gRecRawActions')]
 s=sub(s,key,''.join('pub32("xe-rec-'+n+'",__atomic_load_n(&'+v+',__ATOMIC_RELAXED));\n            ' for n,v in props)+key)
 check('gRecPostResetAwaitKind' not in s and s.count('FunctionCast(xeCsbA2I, gOrgCsbA2I)')==2,'calls')
 shutil.copytree(ref/'source',lab/'source')
 (lab/'source'/f).write_text(s)
 (lab/'changes.diff').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),'a/'+f,'b/'+f)))
 (lab/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAPost38.kext'))
 sp.run([sys.executable,lab/'build.py'],stdout=(a/'build.log').open('w'),check=True)
if __name__=='__main__':build()
