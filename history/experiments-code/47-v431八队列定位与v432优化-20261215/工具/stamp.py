from pathlib import Path
p=Path('工具/trace.py')
s=p.read_text().replace("Path('诊断',version)","Path('诊断','stamp'+version)").replace('profile.mm','stamp.mm').replace("p/'profile'","p/'stamp'")
s=s.replace('static __thread uint64_t trace[10];','''static __thread uint64_t trace[10];
static uint64_t callbacks[16384];
uint64_t v9_stamp(uint64_t ticket) {
    return ticket<16384 ? __atomic_load_n(&callbacks[ticket],__ATOMIC_ACQUIRE) : 0;
}''')
s=s.replace("    (d/'queue.m').write_text(head+body+tail)",'''    tail=edit(tail,'    if (!ticket) record_cb_enqueued(self, q);','    trace[8]=ticket; if (!ticket) record_cb_enqueued(self, q);')
    tail=edit(tail,'            (void)done;\\n            complete_q_inflight(ticket);','            if(ticket<16384)__atomic_store_n(&callbacks[ticket],clock_gettime_nsec_np(CLOCK_UPTIME_RAW),__ATOMIC_RELEASE);\\n            complete_q_inflight(ticket);')
    (d/'queue.m').write_text(head+body+tail)''')
s=s.replace(' if(!readTrace)return 17;',' auto stamp=(U(*)(U))dlsym(RTLD_DEFAULT,"v9_stamp");\n if(!readTrace||!stamp)return 17;')
s=s.replace('    puts("");','    printf(" %llu %llu",a.x[8],stamp(a.x[8]));puts("");')
exec(compile(s,'stamp-build','exec'))
