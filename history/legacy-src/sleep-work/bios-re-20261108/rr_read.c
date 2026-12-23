/*
 * rr_read.c — 通过 OEM mailbox 读命令 (RR_M, 命令 0x80) 读 EC XRAM。
 *
 * 协议（来自 DSDT RR_M，寄存器在 ECW2 共享内存 0xFE0D0700）：
 *   CDT2(0x03) = 地址低字节
 *   CDT1(0x02) = 地址高字节
 *   CMD1(0x01) = 0x80
 *   ESEM(0x00) = 0x0F
 *   轮询 CMD1 直到 0（超时 ~768ms）
 *   读 EDA1(0x40)
 *
 * 用法: sudo ./rr_read [addr1 addr2 ...]   # 地址 16 进制，默认读一组关键寄存器
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#include <string.h>

#define ECW2_BASE 0xFE0D0700ULL
#define ECW2_SIZE 0x100

static volatile uint8_t *ecw2;

static uint8_t rr_read(uint16_t addr) {
    ecw2[0x03] = (uint8_t)(addr & 0xFF);        // CDT2 (低字节)
    ecw2[0x02] = (uint8_t)((addr >> 8) & 0xFF); // CDT1 (高字节)
    ecw2[0x01] = 0x80;                          // CMD1 = 0x80 (读)
    ecw2[0x00] = 0x0F;                          // ESEM = 0x0F (触发)

    int timeout = 0x300;                        // 768 次 * 1ms
    while (ecw2[0x01] && timeout > 0) {
        usleep(1000);
        timeout--;
    }
    if (ecw2[0x01] == 0)
        return ecw2[0x40];                      // EDA1
    return 0xFF;                                // 超时
}

/* WR_M 写：CDT2=低, CDT1=高, CDT3=值, CMD1=0x81, ESEM=0x0F */
static int rr_write(uint16_t addr, uint8_t value) {
    ecw2[0x03] = (uint8_t)(addr & 0xFF);        // CDT2 (低字节)
    ecw2[0x02] = (uint8_t)((addr >> 8) & 0xFF); // CDT1 (高字节)
    ecw2[0x04] = value;                         // CDT3 (值)
    ecw2[0x01] = 0x81;                          // CMD1 = 0x81 (写)
    ecw2[0x00] = 0x0F;                          // ESEM = 0x0F (触发)

    int timeout = 0x300;
    while (ecw2[0x01] && timeout > 0) {
        usleep(1000);
        timeout--;
    }
    return (ecw2[0x01] == 0) ? 0 : -1;          // 0 = 成功, -1 = 超时
}

int main(int argc, char **argv) {
    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) { perror("open /dev/mem"); return 1; }

    /* 页对齐 mmap 0xFE0D0000，覆盖 ECW2 */
    volatile uint8_t *base = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE,
                                  MAP_SHARED, fd, 0xFE0D0000ULL);
    if (base == MAP_FAILED) { perror("mmap"); return 1; }
    ecw2 = base + 0x700;

    /* 写模式: -w addr=value  (可多次) */
    int write_mode = 0;
    if (argc > 1 && strcmp(argv[1], "-w") == 0) {
        write_mode = 1;
        for (int i = 2; i < argc; i++) {
            char *eq = strchr(argv[i], '=');
            if (!eq) { fprintf(stderr, "用法: -w addr=value\n"); return 1; }
            *eq = 0;
            uint16_t addr = (uint16_t)strtol(argv[i], NULL, 16);
            uint8_t value = (uint8_t)strtol(eq + 1, NULL, 16);
            int rc = rr_write(addr, value);
            printf("WR_M 写 XRAM[0x%04X] = 0x%02X  %s\n", addr, value,
                   rc == 0 ? "OK" : "超时");
        }
        munmap((void *)base, 0x1000);
        close(fd);
        return 0;
    }

    /* 默认关键地址 */
    uint16_t addrs[16];
    int n = 0;
    if (argc > 1) {
        for (int i = 1; i < argc && n < 16; i++)
            addrs[n++] = (uint16_t)strtol(argv[i], NULL, 16);
    } else {
        addrs[n++] = 0x04F1;  // EC 电源状态 (0=S0, 3=S3, 5=S5)
        addrs[n++] = 0x04F2;  // 挂起状态
        addrs[n++] = 0x04F3;  // 临时阶段码
        addrs[n++] = 0x04F6;  // 关机原因码 (0xB1=S4/S5入口, 0xB4=S3→S5)
        addrs[n++] = 0x04FE;  // 事件记录 (0x31/0x35=S3退出, 0x55=SLP_S4#高)
        addrs[n++] = 0x3202;  // eSPI VW Index 2 (bit0=SLP_S3#, bit1=SLP_S4#)
        addrs[n++] = 0x3203;
        addrs[n++] = 0x3204;
    }

    printf("=== EC XRAM 读取 (RR_M, 命令 0x80) ===\n");
    for (int i = 0; i < n; i++) {
        uint8_t v = rr_read(addrs[i]);
        printf("XRAM[0x%04X] = 0x%02X\n", addrs[i], v);
    }

    munmap((void *)base, 0x1000);
    close(fd);
    return 0;
}
