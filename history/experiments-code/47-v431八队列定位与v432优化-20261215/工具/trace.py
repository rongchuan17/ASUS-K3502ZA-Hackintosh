from pathlib import Path
import subprocess as sp,sys
p=Path('工具')
def edit(s,k,v):
    assert s.count(k)==1,k
    return s.replace(k,v)
for version in sys.argv[1:]:
    d=Path('诊断',version)
    d.mkdir(exist_ok=True)
    source={'430':next(Path('..').glob('44-*'))/'候选/metal-v430/source','431':next(Path('..').glob('46-*'))/'候选/metal-v431/source','432':Path('候选/source')}[version]
    s=(source/'queue-candidate.m').read_text()
    s=edit(s,'static void wait_queue_inflight(','''
static __thread uint64_t trace[10];
void v9_profile_read(uint64_t *out) { memcpy(out,trace,sizeof(trace)); }
#define MARK(N) trace[N]=clock_gettime_nsec_np(CLOCK_UPTIME_RAW)
static void wait_queue_inflight(''')
    s=edit(s,'pthread_cond_timedwait_relative_np(&g_split_cv,','trace[7]++; pthread_cond_timedwait_relative_np(&g_split_cv,') if 'pthread_cond_timedwait_relative_np(&g_split_cv,' in s else edit(s,'pthread_cond_timedwait_relative_np(&split->cv,','trace[7]++; pthread_cond_timedwait_relative_np(&split->cv,')
    body='static void hook_cb_commit(id self, SEL cmd) {'
    head,tail=s.split(body)
    for i,key in enumerate(['    CommitSnap snap;', '    int mq_limit = __atomic_load_n(&g_mq_pace_limit, __ATOMIC_RELAXED);','    ticket = reserve_q_handoff(', '            if (conflict) wait_queue_inflight(', '    const bool initial = ticket && can_track_error_transition(self);','    @try { call_native_commit_preserving_tls(self, cmd); }','    if (wake) {']):
        assert key in tail
        tail=tail.replace(key,('    memset(trace,0,sizeof(trace));' if i==0 else '')+'    MARK('+str(i)+');\n'+key,1)
    (d/'queue.m').write_text(head+body+tail)
    sp.run(['clang','-I',source,'-O2','-fblocks','-fno-objc-arc','-fobjc-weak','-dynamiclib',d/'queue.m','-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation','-o',d/'trace.dylib'],check=True)
    sp.run(['codesign','-f','-s','-',d/'trace.dylib'],check=True)
s=(p/'mixed.mm').read_text()
s=edit(s,'struct Data {','''struct Sample { U x[10],start,end,cpu; };
struct Data { std::vector<Sample> details; ''')
s=edit(s,' std::vector<Data> r(n);',''' auto readTrace=(void(*)(U*))dlsym(RTLD_DEFAULT,"v9_profile_read");
 if(!readTrace)return 17;
 std::vector<Data> r(n);''')
s=edit(s,'result.commits.reserve(2*count);','''result.commits.reserve(2*count);result.details.resize(2*count);
   auto record=[&](id<MTLCommandBuffer> cb,int i) {
      auto &s=result.details[i];
      U cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
      s.start=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
      [cb commit];
      s.end=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
      s.cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-cpu;
      readTrace(s.x);
      result.commits.push_back((s.end-s.start)*1e-6);
   };''')
s=edit(s,'double t=ms();[a commit];result.commits.push_back(ms()-t);','record(a,2*k);')
s=edit(s,'t=ms();[b commit];result.commits.push_back(ms()-t);','record(b,2*k+1);')
s=edit(s,' std::sort(lat.begin(),lat.end());',''' for(int j=0;j<n;j++)for(int k=0;k<2*count;k++){
    auto &a=r[j].details[k];
    printf("T %d %d %llu %llu %llu",j,k,a.start,a.end,a.cpu);
    for(int i=0;i<8;i++)printf(" %llu",a.x[i]);
    puts("");
 }
 std::sort(lat.begin(),lat.end());''')
(p/'profile.mm').write_text(s)
sp.run(['clang++','-O2','-std=c++17','-fobjc-arc','-framework','Metal','-framework','Foundation',p/'profile.mm','-o',p/'profile'],check=True)
