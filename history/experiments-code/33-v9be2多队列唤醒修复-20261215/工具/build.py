"""Build offline v4.24. No loading in applications or system install."""
from pathlib import Path
import subprocess as sp,hashlib,difflib,shutil,json
root=Path(__file__).resolve().parents[1]; dst=root/'候选/metal-v424'
base=next(root.parent.glob('31-v9be2并发*'))
prev=base/'候选/metal-v423'
lib='libv9mtlinitfix.dylib'
system=Path('/Library/GPUBundles/V9AV1')/lib
def check(b,m):
 if not b:raise ValueError(m)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for line in (base/'SHA256SUMS.txt').read_text().splitlines():
 h,p=line.split('  ',1);check(sha(base/p)==h,p)
check(sha(system)=='cb9234403711f18bd500b5bc197cce92537b56bea094332b8586f7bf3131ed88','system changed')
shutil.copytree(prev/'source',dst/'source')
q=dst/'source/queue-candidate.m';old=s=q.read_text()
def sub(a,b):
 global s
 check(s.count(a)==1,a);s=s.replace(a,b)
sub('v4.23 bounded pacing completion candidate','v4.24 multi-queue notification candidate')
sub('#define V9MTL_VERSION_STR "v4.23"','#define V9MTL_VERSION_STR "v4.24"')
sub('V9MTL_V423_FORCE','V9MTL_V424_FORCE')
# Evicting a queue profile or modifying its classification can change a peer's
# limit without completing a ticket. Never broadcast under either lock.
sig='static QueuePaceProfile *find_or_alloc_q_profile_locked(void *q, uint64_t now) {'
sub(sig,'''static inline bool shallow_now_locked(const QueuePaceProfile *p, uint64_t now) {
    return p->q && p->last_shallow_ns && now >= p->last_shallow_ns &&
           now - p->last_shallow_ns <= MQ_SHALLOW_WINDOW_NS &&
           p->shallow_hits >= 3u && p->shallow_hits > p->burst_hits * 2u &&
           p->ema_inflight_x100 <= 50u;
}
static QueuePaceProfile *find_q_with_change_locked(void *q, uint64_t now, bool *changed) {''')
sub('    memset(&g_q_profiles[idx], 0, sizeof(QueuePaceProfile));','''    if (changed && shallow_now_locked(&g_q_profiles[idx], now)) *changed = true;
    memset(&g_q_profiles[idx], 0, sizeof(QueuePaceProfile));''')
sub('static bool has_active_shallow_peer_locked(','''static inline __attribute__((unused)) QueuePaceProfile *find_or_alloc_q_profile_locked(void *q, uint64_t now) {
    return find_q_with_change_locked(q, now, NULL);
}
static bool has_active_shallow_peer_locked(''')
sub('''if (p->last_shallow_ns != 0 && now >= p->last_shallow_ns &&
            (now - p->last_shallow_ns) <= MQ_SHALLOW_WINDOW_NS &&
            p->shallow_hits >= 3u && p->shallow_hits > p->burst_hits * 2u &&
            p->ema_inflight_x100 <= 50u)''','if (shallow_now_locked(p, now))')
sub('bool record_profile, uint64_t now, uint64_t *recheck)', 'bool record_profile, uint64_t now, uint64_t *recheck, bool *peer_change)')
sub('''        prof = find_or_alloc_q_profile_locked(q, now);
        decay_q_profile_locked(prof, now);''','''        prof = find_q_with_change_locked(q, now, peer_change);
        const bool was_shallow = shallow_now_locked(prof, now);
        decay_q_profile_locked(prof, now);''')
sub('''            prof->burst_hits >>= 1;
        }
    }
    if (!other_q''','''            prof->burst_hits >>= 1;
        }
        if (peer_change && was_shallow != shallow_now_locked(prof, now)) *peer_change = true;
    }
    if (!other_q''')
sub('    bool need = mq_pace_should_wait_locked(', '    bool peer_change = false;\n    bool need = mq_pace_should_wait_locked(')
sub('''interactive_mode, true, start_ns, NULL);
    os_unfair_lock_unlock(&g_eng_lock);''','''interactive_mode, true, start_ns, NULL, &peer_change);
    os_unfair_lock_unlock(&g_eng_lock);
    if (peer_change && interactive_mode) signal_all_pace_stripes_if_any();''')
sub('interactive_mode, false, now, &recheck);','interactive_mode, false, now, &recheck, NULL);\n        bool evicted = false;')
sub('QueuePaceProfile *prof = find_or_alloc_q_profile_locked(q, now);','QueuePaceProfile *prof = find_q_with_change_locked(q, now, &evicted);')
sub('''            pthread_mutex_unlock(&st->mtx);
            return;
        }
        uint64_t before_sleep''','''            pthread_mutex_unlock(&st->mtx);
            if (evicted && interactive_mode) signal_all_pace_stripes_if_any();
            return;
        }
        uint64_t before_sleep''')
a=s.index('static void complete_q_inflight(')
b=s.index('static void clear_inflight_identity(',a)
s=s[:a]+(root/'工具/complete.inc').read_text()+'\n'+s[b:]
for a,b in [('static bool queue_conflict_locked(', 'static bool get_cb_snapshot('),('static void hook_cb_commit(', '// QuartzCore can suppress'),('static uint64_t reserve_q_inflight(', 'static void complete_q_inflight('),('static void clear_inflight_identity(', 'static void hook_cb_commit(')]:
 check(old[old.index(a):old.index(b,old.index(a))] in s,'preserve '+a)
q.write_text(s)
(dst/'v423-v424.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),fromfile='a/source/queue-candidate.m',tofile='b/source/queue-candidate.m')))
sp.run(['/usr/bin/clang','-O2','-dynamiclib','-fblocks','-fno-objc-arc','-framework','Foundation','-framework','IOSurface','-framework','Metal','-framework','CoreFoundation','-install_name','/Library/GPUBundles/V9AV1/'+lib,q,'-o',dst/lib],check=True)
for args in [['-s','-','--force'],['--verify','--strict']]:sp.run(['/usr/bin/codesign',*args,dst/lib],check=True)
def exports(p):return sorted(sp.check_output(['/usr/bin/nm','-gjU',p],text=True).splitlines())
check(exports(dst/lib)==exports(system)==exports(prev/lib),'exports')
print(json.dumps(dict(exports=len(exports(system)),system=sha(system),candidate=sha(dst/lib),prior=sha(prev/lib),installed=False),indent=2))
