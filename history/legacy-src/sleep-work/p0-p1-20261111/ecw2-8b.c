/*
 * ecw2-8b.c — 0x8B 信箱命令软件验证工具(Linux, /dev/mem)。
 *
 * 依据:work/p0-p1-20261111/8b-software-verify.md(2026-11-11 修正版)
 * ECW2 窗口 0xFE0D0700: ESEM@0x00, CMD1@0x01, CDT1@0x02, CDT2@0x03,
 *                    CDT3@0x04, CDT4@0x05, CDT5@0x06, EDA1@0x40
 *
 * 关键机制:S0 下请求路径(0xB47A)入口 0xAE10 预置 0x1120=4(bit2=1),
 * 等待循环把 bit2=1 当中止 → 0x04F2=3 立即自我消费(微秒~毫秒级)。
 * 阳性判据:0x04F2 高频采样竞争命中 3,或 0x1120 变为 4(确定性痕迹)。
 *
 * 子命令:
 *   state                读取关键状态寄存器(只读,含 0x0492/0x1120/0x0132)
 *   neg  <v>             阴性边界: CMD1=0x8B, CDT1=<v> (范围外), 期望 EDA1=0xFF, 0x04F2 不变
 *   pos  <v>             阳性:     CMD1=0x8B, CDT1=<v> (3..5), 期望 0x04F2 短暂=<v> 且/或 0x1120=4
 *   ctrl9a <op>          对照:     CMD1=0x9A, CDT2=<op> (SR_T 式块读), 期望 0x04F2 不变
 *   exit                 异常兜底:0x1120 |= 0x04 读改写, 期望 0x04F2 -> 0
 *
 * 编译: gcc -O2 -o ecw2-8b ecw2-8b.c
 * 运行: sudo ./ecw2-8b <subcommand> ...
 * 退出码: 0=符合预期 1=参数错误 2=mmap 失败 3=静息失败 4=超时
 *         5=EDA1 与预期不符 6=阳性判据未满足 7=退出失败
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <string.h>
#include <time.h>

#define ECW2_BASE 0xFE0D0700ULL

static volatile uint8_t *ecw2;

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + ts.tv_nsec / 1e9;
}

/* RR_M 读: CDT2=lo, CDT1=hi, CMD1=0x80, ESEM=0x0F, 轮询 CMD1, 返回 EDA1 */
static int rr_read(uint16_t addr, uint8_t *out) {
    ecw2[0x03] = (uint8_t)(addr & 0xFF);
    ecw2[0x02] = (uint8_t)((addr >> 8) & 0xFF);
    ecw2[0x01] = 0x80;
    ecw2[0x00] = 0x0F;
    int timeout = 400; /* 400ms */
    while (ecw2[0x01] && timeout > 0) {
        usleep(1000);
        timeout--;
    }
    if (ecw2[0x01] != 0) {
        fprintf(stderr, "[rr_read] 超时 addr=0x%04X\n", addr);
        return -1;
    }
    *out = ecw2[0x40];
    return 0;
}

/* WR_M 写: CDT2=lo, CDT1=hi, CDT3=value, CMD1=0x81, ESEM=0x0F */
static int rr_write(uint16_t addr, uint8_t value) {
    ecw2[0x03] = (uint8_t)(addr & 0xFF);
    ecw2[0x02] = (uint8_t)((addr >> 8) & 0xFF);
    ecw2[0x04] = value;
    ecw2[0x01] = 0x81;
    ecw2[0x00] = 0x0F;
    int timeout = 400;
    while (ecw2[0x01] && timeout > 0) {
        usleep(1000);
        timeout--;
    }
    if (ecw2[0x01] != 0) {
        fprintf(stderr, "[rr_write] 超时 addr=0x%04X\n", addr);
        return -1;
    }
    return 0;
}

/* 通用信箱命令: 写 CDT1..CDT5, CMD1, ESEM; 轮询 CMD1; 返回 EDA1/ESEM */
static int mailbox_cmd(uint8_t cmd, uint8_t cdt1, uint8_t cdt2, uint8_t cdt3,
                       uint8_t cdt4, uint8_t cdt5, uint8_t *eda1, uint8_t *esem) {
    ecw2[0x02] = cdt1;
    ecw2[0x03] = cdt2;
    ecw2[0x04] = cdt3;
    ecw2[0x05] = cdt4;
    ecw2[0x06] = cdt5;
    ecw2[0x01] = cmd;
    ecw2[0x00] = 0x0F;
    int timeout = 600; /* 600ms, SR_T 用 ~768ms */
    while (ecw2[0x01] && timeout > 0) {
        usleep(1000);
        timeout--;
    }
    if (ecw2[0x01] != 0) {
        fprintf(stderr, "[mailbox_cmd] 超时 cmd=0x%02X\n", cmd);
        return -1;
    }
    *eda1 = ecw2[0x40];
    *esem = ecw2[0x00];
    return 0;
}

static int read_state(const char *tag) {
    uint8_t v;
    uint16_t regs[] = {0x0492, 0x04F1, 0x04F2, 0x04F3, 0x04F6, 0x04FE,
                       0x1120, 0x0132, 0x0E65, 0x0E68, 0x3202, 0x3203, 0x3204};
    printf("[%s] t=%.3f", tag, now_s());
    for (size_t i = 0; i < sizeof(regs) / sizeof(regs[0]); i++) {
        if (rr_read(regs[i], &v) != 0)
            printf(" %04X=??", regs[i]);   /* 超时显示 ??, 不用旧值误导 */
        else
            printf(" %04X=%02X", regs[i], v);
    }
    printf("\n");
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "用法: %s state | neg <v> | pos <v> | ctrl9a <op> | exit\n", argv[0]);
        return 1;
    }
    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) {
        perror("open /dev/mem");
        return 2;
    }
    volatile uint8_t *base = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED,
                                  fd, 0xFE0D0000ULL);
    if (base == MAP_FAILED) {
        perror("mmap");
        return 2;
    }
    ecw2 = base + 0x700;

    uint8_t v, eda1, esem;
    int rc = 0;

    if (strcmp(argv[1], "state") == 0) {
        for (int i = 0; i < 3; i++) {
            if (read_state(i == 0 ? "state" : "state") != 0) { rc = 4; break; }
            usleep(300000);
        }
    } else if (strcmp(argv[1], "neg") == 0) {
        uint8_t val = (uint8_t)strtol(argv[2], NULL, 0);
        read_state("pre");
        /* 静息检查: 0x04F2 必须为 0 */
        if (rr_read(0x04F2, &v) != 0 || v != 0) {
            fprintf(stderr, "[neg] 静息失败: 0x04F2=0x%02X\n", v);
            rc = 3;
            goto done;
        }
        double t0 = now_s();
        if (mailbox_cmd(0x8B, val, 0, 0, 0, 0, &eda1, &esem) != 0) { rc = 4; goto done; }
        printf("[neg] cmd=0x8B cdt1=0x%02X -> EDA1=0x%02X ESEM=0x%02X t=%.3f\n",
               val, eda1, esem, now_s() - t0);
        if (rr_read(0x04F2, &v) != 0) { rc = 4; goto done; }
        printf("[neg] 0x04F2 = 0x%02X (期望 0x00)\n", v);
        rc = (eda1 == 0xFF && v == 0x00) ? 0 : 5;
    } else if (strcmp(argv[1], "pos") == 0) {
        uint8_t val = (uint8_t)strtol(argv[2], NULL, 0);
        if (val < 3 || val > 5) {
            fprintf(stderr, "[pos] 值必须在 3..5\n");
            rc = 1;
            goto done;
        }
        read_state("pre");
        if (rr_read(0x04F2, &v) != 0 || v != 0) {
            fprintf(stderr, "[pos] 静息失败: 0x04F2=0x%02X\n", v);
            rc = 3;
            goto done;
        }
        uint8_t pre1120;
        if (rr_read(0x1120, &pre1120) != 0) { rc = 4; goto done; }
        double t0 = now_s();
        if (mailbox_cmd(0x8B, val, 0, 0, 0, 0, &eda1, &esem) != 0) { rc = 4; goto done; }
        printf("[pos] cmd=0x8B cdt1=0x%02X -> EDA1=0x%02X ESEM=0x%02X t=%.3f\n",
               val, eda1, esem, now_s() - t0);
        /* CMD1 清后高频采样 0x04F2(50 次 x 2ms)。
           S0 消费机制(2026-11-11 实证修正): 0xB47A 入口 0xAE10 -> 0xCBB2 -> 0xD073,
           当 0x0EB0 队列计数为 0 时执行 Timer1 超时握手(TH1/TL1=0xBFFF, 约 2 秒),
           期间 EC 主循环(含信箱服务)被占用 —— RR_M 超时属预期, 不是错误。
           之后 0x04F2 自我清 0。 */
        int seen = 0;
        for (int i = 0; i < 50; i++) {
            if (rr_read(0x04F2, &v) != 0) continue;      /* 忙窗口内超时: 继续采样 */
            if (v == val) { seen = 1; break; }
            usleep(2000);
        }
        uint8_t post1120;
        if (rr_read(0x1120, &post1120) != 0) { rc = 4; goto done; }
        printf("[pos] 0x04F2 采样命中=0x%02X(%s), 0x1120: 0x%02X -> 0x%02X (t=%.3f)\n",
               seen ? val : 0, seen ? "是" : "否", pre1120, post1120,
               now_s() - t0);
        /* 等待自我清 0(最长 5s; 忙窗口属预期, 期间读到超时就继续等) */
        double deadline = now_s() + 5.0;
        int cleared = 0;
        while (now_s() < deadline) {
            if (rr_read(0x04F2, &v) == 0 && v == 0x00) { cleared = 1; break; }
            usleep(100000);
        }
        printf("[pos] 终态 0x04F2=0x%02X (期望 0x00, 距发出约 %.2fs), 阳性=%s\n",
               cleared ? 0 : v, now_s() - t0, seen ? "是" : "否");
        rc = (seen && cleared) ? 0 : 6;
    } else if (strcmp(argv[1], "ctrl9a") == 0) {
        uint8_t op = (uint8_t)strtol(argv[2], NULL, 0);
        read_state("pre");
        if (rr_read(0x04F2, &v) != 0 || v != 0) {
            fprintf(stderr, "[ctrl9a] 静息失败: 0x04F2=0x%02X\n", v);
            rc = 3;
            goto done;
        }
        double t0 = now_s();
        if (mailbox_cmd(0x9A, 0x00, op, 0x00, 0x00, 0x00, &eda1, &esem) != 0) { rc = 4; goto done; }
        printf("[ctrl9a] cmd=0x9A cdt2=0x%02X -> EDA1=0x%02X ESEM=0x%02X t=%.3f\n",
               op, eda1, esem, now_s() - t0);
        if (rr_read(0x04F2, &v) != 0) { rc = 4; goto done; }
        printf("[ctrl9a] 0x04F2 = 0x%02X (期望 0x00)\n", v);
        rc = (v == 0x00) ? 0 : 6;
    } else if (strcmp(argv[1], "exit") == 0) {
        uint8_t c1120;
        if (rr_read(0x1120, &c1120) != 0) { rc = 4; goto done; }
        if (rr_write(0x1120, c1120 | 0x04) != 0) { rc = 4; goto done; }
        usleep(500000);
        read_state("post");
        if (rr_read(0x04F2, &v) != 0) { rc = 4; goto done; }
        rc = (v == 0x00) ? 0 : 7;
    } else {
        fprintf(stderr, "未知子命令: %s\n", argv[1]);
        rc = 1;
    }

done:
    read_state("post");
    munmap((void *)base, 0x1000);
    close(fd);
    return rc;
}
