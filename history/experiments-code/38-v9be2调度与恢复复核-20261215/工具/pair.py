from prepare import *
pair=root/'候选/kernel-pair38'
def make():
 check(tree(ref/'source')==json.loads((ref/'candidate-build/source-manifest-after.json').read_text()),'base')
 check(not pair.exists(),'preserve')
 f='kern_gen11.cpp';h='ASUSWakeSourceTrace.hpp'
 s=(ref/'source'/f).read_text();hdr=(ref/'source'/h).read_text()
 s=sub(s,'v9be2-rcs-bounded-restore','v9be2-pair38')
 j=s.index('static void asusWakeSourceEvent(')
 helper=s[j:s.index('\n}',j)+2]
 paired='''// Both records describe one sampled CSB entry. Reserve adjacent sequence numbers
// per enabled destination, using one observation time for raw and decoded data.
static inline void asusWakeCsbPair(uint32_t engine, uint32_t idx, uint32_t low,
                                    uint32_t high, uint32_t type, uint32_t ctx) {
'''+helper[helper.index('    const bool global'):].replace('.append(event,ns,engine,a,b,c,d);','.appendCsb(ns,engine,idx,low,high,type,ctx);')
 s=sub(s,helper,helper+'\n'+paired)
 s=sub(s,'''asusWakeSourceEvent(5070,traceDesc[0],idx,lo,hi);
        asusWakeSourceEvent(5071,traceDesc[0],idx,out?out[0]:0,out?out[1]:0);''','''asusWakeCsbPair(traceDesc[0],idx,lo,hi,out?out[0]:0,out?out[1]:0);''')
 old='''        const uint32_t seq=__atomic_add_fetch(&next,1u,__ATOMIC_RELAXED);
        auto &r=events[(seq-1u)%Capacity];'''
 hdr=sub(hdr,old,'''        const uint32_t seq=__atomic_add_fetch(&next,1u,__ATOMIC_RELAXED);
        commit(seq,event,now,engine,a,b,c,d);
    }
    void appendCsb(uint64_t now, uint32_t engine, uint32_t idx, uint32_t lo,
                   uint32_t hi, uint32_t type, uint32_t ctx) {
        static_assert(Capacity>=2,"pair capacity");
        if (__atomic_load_n(&frozen,__ATOMIC_ACQUIRE)) return;
        const uint32_t base=__atomic_fetch_add(&next,2u,__ATOMIC_RELAXED);
        commit(base+1u,5070,now,engine,idx,lo,hi,0);
        commit(base+2u,5071,now,engine,idx,type,ctx,0);
    }
private:
    // Reservation is paired. The two existing per-record commit markers remain independent.
    void commit(uint32_t seq, uint32_t event, uint64_t now, uint32_t engine,
                uint32_t a, uint32_t b, uint32_t c, uint32_t d) {
        auto &r=events[(seq-1u)%Capacity];''')
 hdr=sub(hdr,'    void append(uint32_t event,','public:\n    void append(uint32_t event,')
 shutil.copytree(ref/'source',pair/'source')
 delta=[]
 for name,body in [(f,s),(h,hdr)]:
  dst=pair/'source'/name
  delta.extend(difflib.unified_diff(dst.read_text().splitlines(True),body.splitlines(True),'a/'+name,'b/'+name))
  dst.write_text(body)
 (pair/'changes.diff').write_text(''.join(delta))
 (pair/'build.py').write_text(sub((ref/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAPair38.kext'))
 sp.run([sys.executable,pair/'build.py'],stdout=(a/'pair-build.log').open('w'),check=True)
if __name__=='__main__':make()
