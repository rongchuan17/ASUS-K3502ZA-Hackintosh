from pathlib import Path
p=Path('候选/source/queue-candidate.m')
s=p.read_text().replace('v4.32','v4.33').replace('struct QueueInflightNode *next;', 'struct QueueInflightNode *next, *bucket_next;')
k='static QueueInflightNode *g_q_nodes = NULL;'
s=s.replace(k,k+'''
// Secondary index under g_eng_lock. Global pacing still sees all tickets.
static QueueInflightNode *q_heads[64];
static inline QueueInflightNode **bucket(void *q) {
    uintptr_t x=(uintptr_t)q>>4;
    return &q_heads[((x^(x>>9))*0x9e3779b97f4a7c15ull)>>58];
}
static inline void unlink_bucket(QueueInflightNode *n) {
    QueueInflightNode **pp=bucket(n->q);
    while (*pp && *pp!=n) pp=&(*pp)->bucket_next;
    if (*pp) *pp=n->bucket_next;
}
''')
s=s.replace('n->next=g_q_nodes; g_q_nodes=n;', '''n->next=g_q_nodes; g_q_nodes=n;
    QueueInflightNode **head=bucket(q);
    n->bucket_next=*head; *head=n;''')
assert s.count('recycle_q_node_locked(n);')==2
s=s.replace('recycle_q_node_locked(n);','unlink_bucket(n);\n            recycle_q_node_locked(n);')
lines=s.splitlines(True)
for i,l in enumerate(lines):
 if 'for' in l and 'n=g_q_nodes' in l and 'n->q' in l+lines[i+1]:
  print(l.strip())
  lines[i]=l.replace('n=g_q_nodes','n=*bucket(q)').replace('n=n->next','n=n->bucket_next')
p.write_text(''.join(lines))
d=Path('候选/kernel')
p=d/'build.py'
p.write_text(p.read_text().replace('V9bf2CSB3','V9bg').replace('v9bf2-CSB3','v9bg'))
p=d/'source/ASUSGtFreqPolicy.hpp'
s=p.read_text().replace('if (busyPct >= cfg.maxBusyPct','if (liveInFlightNs >= cfg.heavyBatchNs || busyPct >= cfg.maxBusyPct')
p.write_text(s)
p=d/'source/kern_gen11.cpp'
s=p.read_text().replace('v9bf2-csb3-sync','v9bg-index-recovery').replace('if (age > 250000000ULL)', 'if (age > 1000000000ULL)')
s=s.replace('auto delay=[](uint32_t us){ IODelay(us); ASUSCsbSemWaitFix::readFence(); };','''// Only after the probe verified the latest slot, previous start
                // and first unsuccessful reread. Never flush MMIO or invent a reason.
                bool refreshed=false;
                auto delay=[&](uint32_t us){
                    if(!refreshed && !(reinterpret_cast<uintptr_t>(hwsPage)&63u)){
                        refreshed=true;
                        asm volatile("clflush (%0); clflush (%1); mfence"
                            :: "r"(hwsPage+0x40),"r"(hwsPage+0xbc) : "memory");
                    }
                    IODelay(us); ASUSCsbSemWaitFix::readFence();
                };''')
p.write_text(s)
