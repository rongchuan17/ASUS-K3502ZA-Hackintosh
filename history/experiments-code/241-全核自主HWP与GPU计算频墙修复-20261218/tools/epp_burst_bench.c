// epp_burst_bench.c — Measures 3s idle watts + 1T (2s) + 4T (2s) + 12T (3s) exact 1-cycle GHz under current EPP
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

static int read_sensors(XpSensors *s) {
    size_t len = sizeof(*s); memset(s, 0, sizeof(*s));
    return sysctlbyname("debug.xepm.sensors", s, &len, NULL, 0);
}
static double now_s(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec * 1e-9; }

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

typedef struct { int id; volatile int *stop; uint64_t cyc; uint64_t sink; } W;
static void *wfn(void *p) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    W *w = (W *)p;
    uint64_t inc = 0x9e3779b97f4a7c15ULL ^ (uint64_t)(w->id + 1);
    while (!*w->stop) {
        w->sink ^= dep_add_chain(250000ULL, inc);
        w->cyc += 4000000ULL;
    }
    return NULL;
}

static void run_load(const char *tag, int nt, int secs) {
    volatile int stop = 0;
    pthread_t th[16]; W ws[16]; memset(ws, 0, sizeof(ws));
    XpSensors s0, s1; read_sensors(&s0);
    double t0 = now_s();
    for (int i = 0; i < nt; ++i) { ws[i].id = i; ws[i].stop = &stop; pthread_create(&th[i], NULL, wfn, &ws[i]); }
    sleep((unsigned)secs);
    stop = 1;
    for (int i = 0; i < nt; ++i) pthread_join(th[i], NULL);
    double dt = now_s() - t0;
    read_sensors(&s1);
    uint64_t tot = 0; for (int i = 0; i < nt; ++i) tot += ws[i].cyc;
    double sc = 1.0 / (double)(1ULL << s1.eunit);
    double wpkg = (double)((s1.epkg - s0.epkg) & 0xffffffffULL) * sc / dt;
    printf("  %-4s: %6.2f Gcyc/s | Pkg=%4.1fW | Temp=%2uC\n", tag, (double)tot / (dt * 1e9), wpkg, s1.pkg);
}

int main(void) {
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    int epp = -1; size_t sz = sizeof(epp);
    sysctlbyname("debug.xepm.epp", &epp, &sz, NULL, 0);
    // 3s clean idle first
    sleep(2);
    XpSensors s0, s1; read_sensors(&s0); double t0 = now_s();
    sleep(3);
    read_sensors(&s1); double dt = now_s() - t0;
    double sc = 1.0 / (double)(1ULL << s1.eunit);
    double wpkg = (double)((s1.epkg - s0.epkg) & 0xffffffffULL) * sc / dt;
    double wia  = (double)((s1.eia  - s0.eia)  & 0xffffffffULL) * sc / dt;
    printf("[EPP=%3d] IDLE: Pkg=%4.2fW IA=%4.2fW Temp=%2uC\n", epp, wpkg, wia, s1.pkg);
    run_load("1T",  1, 2);
    run_load("4T",  4, 2);
    run_load("12T", 12, 3);
    return 0;
}
