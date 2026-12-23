// verify_perf1_live.c — Reads debug.xepm.hwp_dump (all 12 CPUs MSR 0x771 & 0x774) + runs 10s per-core 1-cycle true-GHz stress
#include <pthread.h>
#include <pthread/qos.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    uint32_t ver, ncpu, tjmax, pkg;
    uint8_t  core[32], type[32];
    uint32_t eunit, pad;
    uint64_t epkg, eia, egt;
} XpSensors;

typedef struct {
    uint32_t ver, ncpu;
    uint8_t  type[32], apic[32];
    uint64_t cap[32], req[32];
} XpHwpDump;

static int read_sensors(XpSensors *s) {
    size_t len = sizeof(*s); memset(s, 0, sizeof(*s));
    return sysctlbyname("debug.xepm.sensors", s, &len, NULL, 0);
}
static int read_hwp_dump(XpHwpDump *d) {
    size_t len = sizeof(*d); memset(d, 0, sizeof(*d));
    return sysctlbyname("debug.xepm.hwp_dump", d, &len, NULL, 0);
}
static double wall_sec(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
static double thread_cpu_sec(void) { struct timespec ts; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }
static inline uint8_t cur_apic(void) {
    uint32_t a, b, c, d;
    __asm__ volatile("cpuid" : "=a"(a), "=b"(b), "=c"(c), "=d"(d) : "a"(0x01), "c"(0));
    return (uint8_t)(b >> 24);
}
static uint64_t dep_add_chain(uint64_t iters, uint64_t inc) {
    uint64_t acc = 1, i = iters;
    __asm__ volatile(
        ".p2align 4\n\t1:\n\t"
        "addq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\t"
        "addq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\t"
        "addq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\t"
        "addq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\taddq %2, %0\n\t"
        "subq $1, %1\n\tjnz 1b\n\t"
        : "+r"(acc), "+r"(i) : "r"(inc) : "cc"
    );
    return acc;
}

typedef struct {
    int id;
    volatile int *stop;
    uint64_t ap_cyc[64];
    uint64_t ap_ns[64];
    uint64_t sink;
} Worker;

static void *wfn(void *p) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    Worker *w = (Worker *)p;
    uint64_t inc = 0x9e3779b97f4a7c15ULL ^ (uint64_t)(w->id + 1);
    while (!*w->stop) {
        uint8_t a0 = cur_apic();
        double t0 = thread_cpu_sec();
        w->sink ^= dep_add_chain(125000ULL, inc);
        double t1 = thread_cpu_sec();
        uint8_t a1 = cur_apic();
        if (a0 == a1 && a0 < 64 && t1 > t0) {
            __atomic_fetch_add(&w->ap_cyc[a0], 2000000ULL, __ATOMIC_RELAXED);
            __atomic_fetch_add(&w->ap_ns[a0], (uint64_t)((t1 - t0) * 1e9), __ATOMIC_RELAXED);
        }
    }
    return NULL;
}

static const int APICS[12] = {0, 8, 16, 24, 32, 34, 36, 38, 40, 42, 44, 46};

int main(void) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    int hwp = -1, hwp_auto = -1, epp = -1;
    uint32_t syncs = 0;
    size_t sz = sizeof(int);
    sysctlbyname("debug.xepm.hwp", &hwp, &sz, NULL, 0);
    sysctlbyname("debug.xepm.hwp_auto", &hwp_auto, &sz, NULL, 0);
    sysctlbyname("debug.xepm.epp", &epp, &sz, NULL, 0);
    sz = sizeof(syncs);
    sysctlbyname("debug.xepm.hwp_syncs", &syncs, &sz, NULL, 0);
    printf("=== 1. HWP Sysctl & All-Core MSR 0x771/0x774 Snapshot ===\n");
    printf("  hwp=%d hwp_auto=%d hwp_syncs=%u epp=%d\n", hwp, hwp_auto, syncs, epp);

    XpHwpDump d;
    if (read_hwp_dump(&d) == 0) {
        printf("  cpu | type | apic | cap(hi/guar/eff/lo)  | req(min/max/des/epp/pkg)\n");
        for (uint32_t c = 0; c < d.ncpu && c < 32; ++c) {
            uint64_t cap = d.cap[c], req = d.req[c];
            printf("  %3u |  %s   |  %2u  | %3llu/%3llu/%3llu/%3llu      | %3llu/%3llu/%3llu/%3llu/pkg=%llu\n",
                   c, d.type[c] == 0x40 ? "P" : (d.type[c] == 0x20 ? "E" : "?"), d.apic[c],
                   (unsigned long long)(cap & 0xff), (unsigned long long)((cap >> 8) & 0xff),
                   (unsigned long long)((cap >> 16) & 0xff), (unsigned long long)((cap >> 24) & 0xff),
                   (unsigned long long)(req & 0xff), (unsigned long long)((req >> 8) & 0xff),
                   (unsigned long long)((req >> 16) & 0xff), (unsigned long long)((req >> 24) & 0xff),
                   (unsigned long long)((req >> 42) & 1));
        }
    } else {
        printf("  debug.xepm.hwp_dump unavailable\n");
    }

    printf("\n=== 2. 12T All-Core Exact Per-Core Clock Time Series (8s) ===\n");
    volatile int stop = 0;
    pthread_t th[12]; Worker ws[12]; memset(ws, 0, sizeof(ws));
    for (int i = 0; i < 12; ++i) { ws[i].id = i; ws[i].stop = &stop; pthread_create(&th[i], NULL, wfn, &ws[i]); }
    uint64_t prev_cyc[64] = {0}, prev_ns[64] = {0};
    XpSensors s0; read_sensors(&s0);
    double tw0 = wall_sec();
    printf("sec |   P0   P1   P2   P3 |   E0   E1   E2   E3 |   E4   E5   E6   E7 |  SumGHz | PkgW | PkgT\n");
    for (int s = 1; s <= 8; ++s) {
        sleep(1);
        double tw1 = wall_sec();
        XpSensors s1; read_sensors(&s1);
        double dt = tw1 - tw0;
        double scale = 1.0 / (double)(1ULL << s1.eunit);
        double wpkg = (double)((s1.epkg - s0.epkg) & 0xffffffffULL) * scale / dt;
        printf("%2ds |", s);
        double sum = 0;
        for (int k = 0; k < 12; ++k) {
            int a = APICS[k];
            uint64_t c = 0, n = 0;
            for (int i = 0; i < 12; ++i) {
                c += __atomic_load_n(&ws[i].ap_cyc[a], __ATOMIC_RELAXED);
                n += __atomic_load_n(&ws[i].ap_ns[a], __ATOMIC_RELAXED);
            }
            uint64_t dc = c - prev_cyc[a], dn = n - prev_ns[a];
            prev_cyc[a] = c; prev_ns[a] = n;
            double ghz = dn > 0 ? (double)dc / (double)dn : 0.0;
            sum += ghz;
            if (k == 4 || k == 8) printf(" |");
            printf(" %4.2f", ghz);
        }
        printf(" | %7.2f | %4.1f | %2uC\n", sum, wpkg, s1.pkg);
        fflush(stdout);
        s0 = s1; tw0 = tw1;
    }
    stop = 1;
    for (int i = 0; i < 12; ++i) pthread_join(th[i], NULL);
    return 0;
}
