#define _GNU_SOURCE
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/io.h>
#include <unistd.h>

enum { first = 0x60, length = 0x20, cmos_base = 0x0e };

int main(int argc, char **argv) {
    int check_port74 = argc == 3 && strcmp(argv[2], "--read-only-74") == 0;
    int read_only = check_port74 || (argc == 3 && strcmp(argv[2], "--read-only") == 0);
    unsigned short index_port = read_only && !check_port74 ? 0x72 : 0x74;
    if (argc != 2 && !read_only && !(argc == 3 && strcmp(argv[2], "--with-pm1") == 0)) {
        fprintf(stderr, "usage: %s <rtc_cmos nvmem file> [--with-pm1|--read-only|--read-only-74]\n", argv[0]);
        return 2;
    }
    int fd = open(argv[1], (read_only ? O_RDONLY : O_RDWR) | O_CLOEXEC);
    if (fd < 0) {
        perror("open rtc_cmos nvmem");
        return 1;
    }
    uint8_t before[length], after[length];
    if (pread(fd, before, sizeof(before), first - cmos_base) != sizeof(before)) {
        fprintf(stderr, "cannot read the lower CMOS reference window\n");
        close(fd);
        return 1;
    }
    uint8_t seen[256] = {0};
    unsigned distinct = 0;
    for (unsigned i = 0; i < length; ++i) {
        distinct += !seen[before[i]];
        seen[before[i]] = 1;
    }
    if (distinct < 3 && !read_only) {
        fprintf(stderr, "reference window has too little variation to qualify the alias\n");
        close(fd);
        return 1;
    }
    if (ioperm(index_port, 2, 1) != 0) {
        perror("ioperm RTC index/data");
        close(fd);
        return 1;
    }
    int result = 1;
    uint8_t alternate[2][length];
    for (unsigned pass = 0; pass < 2; ++pass) {
        for (unsigned i = 0; i < length; ++i) {
            outb((uint8_t)(first + i), index_port);
            alternate[pass][i] = inb(index_port + 1);
        }
    }
    int reference_stable = pread(fd, after, sizeof(after), first - cmos_base) == sizeof(after)
                           && memcmp(before, after, sizeof(before)) == 0;
    int alternate_stable = memcmp(alternate[0], alternate[1], length) == 0;
    int matches = memcmp(before, alternate[0], length) == 0;
    if (read_only) {
        printf("index_port=0x%02x data_port=0x%02x\n", index_port, index_port + 1);
        puts("index  rtc_cmos  port_pass1  port_pass2");
        for (unsigned i = 0; i < length; ++i)
            printf("0x%02x   %02x        %02x          %02x\n", first + i, before[i],
                   alternate[0][i], alternate[1][i]);
        printf("reference_stable=%d alternate_stable=%d matches=%d distinct=%u\n",
               reference_stable, alternate_stable, matches, distinct);
    }
    if (!reference_stable || !alternate_stable || !matches || distinct < 3) {
        fprintf(stderr, "RTC alias not qualified; no CMOS data writes were attempted\n");
        goto done;
    }
    if (read_only) {
        result = 0;
        goto done;
    }

    /* Check each selected byte with the same two port writes as the probe. */
    const uint8_t indices[] = {0x7e, 0x76, 0x77};
    unsigned count = argc == 3 ? sizeof(indices) : 1;
    for (unsigned i = 0; i < count; ++i) {
        uint8_t index = indices[i];
        const uint8_t original = before[index - first];
        const uint8_t sample = original ^ 0x5a;
        outb(index, index_port);
        outb(sample, index_port + 1);
        int observed = pread(fd, after, sizeof(after), first - cmos_base) == sizeof(after);
        int restored = pwrite(fd, &original, 1, index - cmos_base) == 1;
        if (observed && after[index - first] == sample) {
            after[index - first] = original;
            observed = memcmp(before, after, sizeof(before)) == 0;
        } else {
            observed = 0;
        }
        if (!restored || pread(fd, after, sizeof(after), first - cmos_base) != sizeof(after)
            || memcmp(before, after, sizeof(before)) != 0) {
            fprintf(stderr, "RTC qualification did not restore the original window; stop and preserve the receipt\n");
            goto done;
        }
        if (!observed) {
            fprintf(stderr, "alternate RTC write did not change exactly the intended byte (0x%02x)\n", index);
            goto done;
        }
    }
    puts("alternate RTC index/data ports verified in S0; original bytes restored");
    result = 0;

done:
    if (ioperm(index_port, 2, 0) != 0) {
        perror("revoke RTC port access");
        result = 1;
    }
    close(fd);
    return result;
}
