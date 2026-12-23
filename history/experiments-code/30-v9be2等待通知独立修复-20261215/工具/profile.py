"""Prepare a source-only boundary test. Never loads a GPU library into another process."""
from context import *
import difflib
check(sha(candidate)==digest,'v422')
src=candidate.parent/'source'/'queue-candidate.m'
old=s=src.read_text()
def change(a,b):
 global s
 check(s.count(a)==1,a)
 s=s.replace(a,b)
change('void *self_q, uint64_t now) {','void *self_q, uint64_t now, uint64_t *recheck) {')
change('''p->ema_inflight_x100 <= 50u) {
            return true;''','''p->ema_inflight_x100 <= 50u) {
            // This qualifying peer can stop qualifying without a submission or completion.
            // Only bound the next recheck, never grant permission to bypass pacing.
            if (recheck) {
                uint64_t age_out = p->last_shallow_ns + MQ_SHALLOW_WINDOW_NS + 1ull;
                uint64_t decay_at = p->last_decay_ns + MQ_SHALLOW_DECAY_NS;
                if (age_out < *recheck) *recheck = age_out;
                if (decay_at < *recheck) *recheck = decay_at;
            }
            return true;''')
change('bool record_profile, uint64_t now) {','bool record_profile, uint64_t now, uint64_t *recheck) {')
change('has_active_shallow_peer_locked(q, now)','has_active_shallow_peer_locked(q, now, recheck)')
change('interactive_mode, true, start_ns);','interactive_mode, true, start_ns, NULL);')
change('''        uint64_t now = uptime_ns();
        os_unfair_lock_lock(&g_eng_lock);
        bool wait_more = mq_pace''','''        uint64_t recheck = deadline;
        os_unfair_lock_lock(&g_eng_lock);
        uint64_t now = uptime_ns();
        bool wait_more = mq_pace''')
change('interactive_mode, false, now);','interactive_mode, false, now, &recheck);')
change('''        uint64_t rem = deadline - now;
        struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
        pthread_cond_timedwait_relative_np(&st->cv, &st->mtx, &rel);''','''        uint64_t before_sleep = uptime_ns();
        if (before_sleep < recheck) {
            uint64_t rem = recheck - before_sleep;
            struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
            pthread_cond_timedwait_relative_np(&st->cv, &st->mtx, &rel);
        }''')
patch=root/'候选'/'profile-timer.diff'
patch.write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/source/queue-candidate.m',tofile='b/source/queue-candidate.m')))
fixture=(scripts/'default.m').read_text().split('static void *waiter')[0]+(scripts/'timer.inc').read_text()
results=[]
for name,code in [('v417',(scripts/'unit-v417/queue-candidate.m').read_text()),('v422',old),('timer',s)]:
 unit=scripts/('profile-'+name);unit.mkdir(exist_ok=True)
 code=code.replace('__attribute__((constructor))','')
 check('__attribute__((constructor' not in code,'disabled')
 (unit/'queue-candidate.m').write_text(code)
 (unit/'test.m').write_text(fixture)
 binary=unit/'test'
 sp.run(['/usr/bin/clang','-O2','-fblocks','-fno-objc-arc','-I',scripts/'unit-v422','-framework','Foundation','-framework','Metal','-framework','IOSurface','-framework','CoreFoundation',unit/'test.m','-o',binary],check=True)
 p=sp.run([binary],timeout=10,text=True,capture_output=True,check=True)
 for line in p.stdout.splitlines():
  mode,i,elapsed,tmo,wakes,waits=line.split(',')
  results.append(dict(version=name,mode=mode,trial=int(i),ms=float(elapsed),timeouts=int(tmo),completed=int(wakes),waits=int(waits)))
table(out/'timer.csv',results)
for name in ('v417','v422','timer'):
 for mode in ('age','decay','held','second','batch'):
  r=[x for x in results if x['version']==name and x['mode']==mode]
  short=mode in ('age','decay')
  v=[x['ms'] for x in r]
  print(name,mode,len(v),min(v),stats.median(v),max(v),sum(x['timeouts'] for x in r))
  check(len(r)==12 and all(x['waits']==1 and x['timeouts']==int(not short) and x['completed']==int(short) for x in r),'counter')
  check((min(v)>=4 and max(v)<20) if name=='timer' and short else min(v)>=24,'duration')
