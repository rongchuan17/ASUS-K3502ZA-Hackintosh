/* ft9366ctl — Standalone macOS CLI for FocalTech FT9366 (2808:a658) fingerprint reader.
 *
 * Commands:
 *   ft9366ctl probe                        Init USB sensor, verify endpoints & reference frame
 *   ft9366ctl capture [-t sec] [--pgm f]   Wait for 1 touch, report frame stats & keypoints
 *   ft9366ctl enroll <name> [-n stages]    Enroll a finger (default 12 touches)
 *   ft9366ctl verify [name] [-t sec]       Verify against <name> or identify all enrolled fingers
 *   ft9366ctl list                         List enrolled fingers
 *   ft9366ctl delete <name>                Delete enrolled finger
 *   ft9366ctl --self-test                  Offline matcher & serialization self-test
 */
#include "ft9366_macos.h"

#include <assert.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static volatile sig_atomic_t gCancel = 0;

static void on_signal(int sig) {
    (void)sig;
    gCancel = 1;
}

static void print_help(void) {
    printf("usage: ft9366ctl probe\n"
           "       ft9366ctl capture [-t seconds] [--pgm out.pgm]\n"
           "       ft9366ctl enroll <name> [-n stages]\n"
           "       ft9366ctl verify [name] [-t seconds]\n"
           "       ft9366ctl list\n"
           "       ft9366ctl delete <name>\n"
           "       ft9366ctl --self-test\n");
}

static int run_self_test(void) {
    /* Generate two distinct synthetic ridge patterns (vertical vs horizontal)
     * and verify: pack/unpack lossless, self-match succeeds, cross-pattern rejects. */
    uint8_t imgA[FT_NPIX], imgB[FT_NPIX];
    for (int y = 0; y < FT_H; y++) {
        for (int x = 0; x < FT_W; x++) {
            /* Curved ridge field A with distinctive frequency modulation */
            float a = sinf((float)x * 0.9f + 1.8f * sinf((float)y * 0.14f)) +
                      0.4f * cosf((float)y * 0.6f + (float)x * 0.35f);
            float b = sinf((float)y * 0.95f - 1.5f * cosf((float)x * 0.16f)) +
                      0.4f * sinf((float)x * 0.55f - (float)y * 0.25f);
            int va = (int)(128.0f + 75.0f * a);
            int vb = (int)(128.0f + 75.0f * b);
            imgA[y * FT_W + x] = (uint8_t)(va < 0 ? 0 : (va > 255 ? 255 : va));
            imgB[y * FT_W + x] = (uint8_t)(vb < 0 ? 0 : (vb > 255 ? 255 : vb));
        }
    }

    FtTemplate tA, tB, tA2;
    int nkA = ft_template_build(imgA, &tA);
    int nkB = ft_template_build(imgB, &tB);
    assert(nkA >= FT_MIN_KEYPOINTS);
    assert(nkB >= FT_MIN_KEYPOINTS);

    uint8_t packed[FT_TEMPLATE_PACKED_SIZE];
    ft_template_pack(&tA, packed);
    assert(ft_template_unpack(packed, sizeof(packed), &tA2) == 0);
    assert(tA2.n == tA.n);
    assert(memcmp(tA2.map, tA.map, FT_NPIX) == 0);

    FtMatchResult rSame, rDiff;
    ft_compare(&tA, &tA2, &rSame);
    ft_compare(&tA, &tB, &rDiff);
    assert(ft_is_match(&rSame) == 1);
    assert(ft_is_match(&rDiff) == 0);

    printf("PASS: offline self-test OK (kpA=%d kpB=%d, self score=%d ratio=%.2f, diff score=%d ratio=%.2f)\n",
           nkA, nkB, rSame.score, rSame.ratio, rDiff.score, rDiff.ratio);
    return 0;
}

static int cmd_probe(void) {
    char err[256] = {0};
    FtDevice *dev = ft_dev_open(err, sizeof(err));
    if (!dev) {
        fprintf(stderr, "probe failed: %s\n", err);
        return 1;
    }
    FtDeviceInfo info;
    ft_dev_get_info(dev, &info);
    printf("Device   = %04X:%04X (bcdDevice 0x%04X)\n", info.vid, info.pid, info.bcdDevice);
    printf("Pipes    = OUT pipe %u (maxPkt=%u), IN pipe %u (maxPkt=%u)\n",
           info.epOutPipe, info.epOutMaxPkt, info.epInPipe, info.epInMaxPkt);
    printf("Init     = %d frames received, reference mean = %.1f, idle IRQ = 0x%04X%s\n",
           info.initFrames, info.refMean, info.idleFlag,
           (info.idleFlag & 0x0002) ? " [FINGER_DOWN]" :
           (info.idleFlag & 0x0010) ? " [FDT_INV]" : " (clean idle)");
    if (info.haveFdtZones) {
        printf("FDT base = [0x%04X, 0x%04X, 0x%04X, 0x%04X] (auto-calibrated -30)\n",
               info.fdtZones[0], info.fdtZones[1], info.fdtZones[2], info.fdtZones[3]);
    }
    ft_dev_close(dev);
    return 0;
}

static int cmd_capture(int timeoutSec, const char *pgmPath) {
    char err[256] = {0};
    FtDevice *dev = ft_dev_open(err, sizeof(err));
    if (!dev) {
        fprintf(stderr, "open failed: %s\n", err);
        return 1;
    }
    FtDeviceInfo info;
    ft_dev_get_info(dev, &info);
    printf("Sensor ready (ref mean %.1f). Place your finger flat and firmly on the sensor (timeout %ds)...\n",
           info.refMean, timeoutSec);
    fflush(stdout);

    FtTouchCapture cap;
    int rc = ft_dev_wait_touch(dev, timeoutSec, &gCancel, &cap, err, sizeof(err));
    ft_dev_close(dev);

    if (rc == 1) {
        fprintf(stderr, "Timeout: no finger detected.\n");
        return 1;
    }
    if (rc == 2) {
        fprintf(stderr, "Cancelled.\n");
        return 130;
    }
    if (rc != 0) {
        fprintf(stderr, "Capture error: %s\n", err);
        return 1;
    }

    printf("Captured %d frame(s), %d usable template(s) (>= %d keypoints):\n",
           cap.usedFrames, cap.validTemplates, FT_MIN_KEYPOINTS);
    int bestK = 0;
    for (int k = 0; k < cap.usedFrames; k++) {
        uint8_t mn = 255, mx = 0;
        double sum = 0.0, rawSum = 0.0;
        for (int i = 0; i < FT_NPIX; i++) {
            uint8_t v = cap.img[k][i];
            if (v < mn) mn = v;
            if (v > mx) mx = v;
            sum += v;
            rawSum += cap.raw[k][i];
        }
        printf("  frame %d: keypoints=%d  rawMean=%.1f  8-bit min=%u max=%u mean=%.1f\n",
               k, cap.keypoints[k], rawSum / (double)FT_NPIX, mn, mx, sum / (double)FT_NPIX);
        if (cap.keypoints[k] > cap.keypoints[bestK]) bestK = k;
    }

    if (pgmPath && cap.usedFrames > 0) {
        FILE *f = fopen(pgmPath, "wb");
        if (f) {
            fprintf(f, "P5\n%d %d\n255\n", FT_W, FT_H);
            fwrite(cap.img[bestK], 1, FT_NPIX, f);
            fclose(f);
            printf("Saved 8-bit preview PGM to %s (frame %d)\n", pgmPath, bestK);
        } else {
            fprintf(stderr, "Warning: failed to write %s\n", pgmPath);
        }
    }
    return 0;
}

static int cmd_enroll(const char *name, int stages) {
    if (!ft_store_valid_name(name)) {
        fprintf(stderr, "Invalid finger name '%s' (use letters, digits, '-', '_').\n", name);
        return 1;
    }
    if (stages < 3 || stages > 20) stages = FT_ENROLL_STAGES_DEFAULT;

    char err[256] = {0};
    FtDevice *dev = ft_dev_open(err, sizeof(err));
    if (!dev) {
        fprintf(stderr, "open failed: %s\n", err);
        return 1;
    }
    FtDeviceInfo info;
    ft_dev_get_info(dev, &info);
    printf("Sensor initialized (reference mean = %.1f).\n", info.refMean);
    if (info.refMean < 700.0) {
        fprintf(stderr, "WARNING: reference mean %.1f is very low (keep finger off sensor during init).\n",
                info.refMean);
    }

    printf("Enrolling '%s' (%d touches). Press flat & firmly, shifting slightly each time.\n",
           name, stages);
    fflush(stdout);

    FtTemplateSet set;
    ft_tset_init(&set);

    int done = 0;
    while (done < stages) {
        printf("[%d/%d] Touch sensor... ", done + 1, stages);
        fflush(stdout);

        FtTouchCapture cap;
        int rc = ft_dev_wait_touch(dev, 30, &gCancel, &cap, err, sizeof(err));
        if (rc == 2) {
            printf("cancelled.\n");
            ft_tset_free(&set);
            ft_dev_close(dev);
            return 130;
        }
        if (rc == 1) {
            printf("timeout, try again.\n");
            continue;
        }
        if (rc != 0) {
            printf("error: %s\n", err);
            ft_tset_free(&set);
            ft_dev_close(dev);
            return 1;
        }

        if (cap.validTemplates == 0) {
            printf("too little detail (kp=%d), press firmer & cover sensor.\n",
                   cap.usedFrames > 0 ? cap.keypoints[0] : 0);
        } else {
            for (int k = 0; k < cap.usedFrames; k++) {
                if (cap.keypoints[k] >= FT_MIN_KEYPOINTS) {
                    ft_tset_push(&set, &cap.tpl[k]);
                }
            }
            done++;
            printf("OK (+%d frames, total %zu templates). Lift finger...\n",
                   cap.validTemplates, set.count);
        }
        fflush(stdout);

        if (done < stages) {
            int rrc = ft_dev_wait_removal(dev, 15, &gCancel, err, sizeof(err));
            if (rrc == 2) {
                ft_tset_free(&set);
                ft_dev_close(dev);
                return 130;
            }
            if (rrc != 0) {
                fprintf(stderr, "Warning waiting for removal: %s\n", err);
            }
        }
    }

    ft_dev_close(dev);
    if (ft_store_save(name, &set, err, sizeof(err)) != 0) {
        fprintf(stderr, "Save failed: %s\n", err);
        ft_tset_free(&set);
        return 1;
    }
    printf("Enrollment complete: saved '%s' (%zu templates).\n", name, set.count);
    ft_tset_free(&set);
    return 0;
}

static int cmd_verify(const char *targetName, int timeoutSec) {
    char names[32][64];
    size_t counts[32];
    int nFingers = 0;

    if (targetName) {
        strncpy(names[0], targetName, 63);
        names[0][63] = '\0';
        nFingers = 1;
    } else {
        nFingers = ft_store_list(names, 32, counts);
        if (nFingers == 0) {
            fprintf(stderr, "No enrolled fingers. Run: ft9366ctl enroll right-index\n");
            return 1;
        }
    }

    FtTemplateSet sets[32];
    char err[256] = {0};
    for (int i = 0; i < nFingers; i++) {
        if (ft_store_load(names[i], &sets[i], err, sizeof(err)) != 0) {
            fprintf(stderr, "Load failed: %s\n", err);
            for (int j = 0; j < i; j++) ft_tset_free(&sets[j]);
            return 1;
        }
    }

    FtDevice *dev = ft_dev_open(err, sizeof(err));
    if (!dev) {
        fprintf(stderr, "open failed: %s\n", err);
        for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);
        return 1;
    }

    printf("Touch sensor to verify%s%s (timeout %ds)...\n",
           targetName ? " against " : "", targetName ? targetName : "", timeoutSec);
    fflush(stdout);

    FtTouchCapture cap;
    int rc = ft_dev_wait_touch(dev, timeoutSec, &gCancel, &cap, err, sizeof(err));
    ft_dev_close(dev);

    if (rc != 0) {
        for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);
        if (rc == 1) fprintf(stderr, "Timeout: no finger detected.\n");
        else if (rc == 2) fprintf(stderr, "Cancelled.\n");
        else fprintf(stderr, "Capture error: %s\n", err);
        return (rc == 2) ? 130 : 2;
    }

    if (cap.validTemplates == 0) {
        for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);
        printf("RETRY: not enough detail (press flat & firmly).\n");
        return 1;
    }

    const char *matchedName = NULL;
    FtMatchResult overallBest = {.score = 0, .ratio = 0.0f, .overlap = 0};

    for (int i = 0; i < nFingers; i++) {
        FtMatchResult r;
        if (ft_match_capture(&cap, &sets[i], &r)) {
            matchedName = names[i];
            overallBest = r;
            break;
        }
        if (r.score > overallBest.score ||
            (r.score == overallBest.score && r.ratio > overallBest.ratio)) {
            overallBest = r;
        }
    }

    for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);

    if (matchedName) {
        printf("MATCH: finger='%s' score=%d (>=%d) ratio=%.2f (>=%.2f) overlap=%d\n",
               matchedName, overallBest.score, FT_ACCEPT_SCORE,
               overallBest.ratio, FT_ACCEPT_RATIO, overallBest.overlap);
        return 0;
    } else {
        printf("NO MATCH: best score=%d (need >=%d) ratio=%.2f (need >=%.2f) overlap=%d\n",
               overallBest.score, FT_ACCEPT_SCORE,
               overallBest.ratio, FT_ACCEPT_RATIO, overallBest.overlap);
        return 1;
    }
}

static int cmd_list(void) {
    char names[32][64];
    size_t counts[32];
    int n = ft_store_list(names, 32, counts);
    if (n == 0) {
        printf("(no enrolled fingers)\n");
        return 0;
    }
    for (int i = 0; i < n; i++) {
        printf("  %-24s (%zu templates)\n", names[i], counts[i]);
    }
    return 0;
}

int main(int argc, char **argv) {
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    if (argc < 2 || strcmp(argv[1], "-h") == 0 || strcmp(argv[1], "--help") == 0) {
        print_help();
        return argc < 2 ? 1 : 0;
    }
    if (strcmp(argv[1], "--self-test") == 0) {
        return run_self_test();
    }
    if (strcmp(argv[1], "probe") == 0) {
        return cmd_probe();
    }
    if (strcmp(argv[1], "capture") == 0) {
        int timeout = 15;
        const char *pgm = NULL;
        for (int i = 2; i < argc; i++) {
            if (strcmp(argv[i], "-t") == 0 && i + 1 < argc) timeout = atoi(argv[++i]);
            else if (strcmp(argv[i], "--pgm") == 0 && i + 1 < argc) pgm = argv[++i];
        }
        return cmd_capture(timeout, pgm);
    }
    if (strcmp(argv[1], "enroll") == 0) {
        if (argc < 3) {
            fprintf(stderr, "usage: ft9366ctl enroll <name> [-n stages]\n");
            return 1;
        }
        const char *name = argv[2];
        int stages = FT_ENROLL_STAGES_DEFAULT;
        for (int i = 3; i < argc; i++) {
            if (strcmp(argv[i], "-n") == 0 && i + 1 < argc) stages = atoi(argv[++i]);
        }
        return cmd_enroll(name, stages);
    }
    if (strcmp(argv[1], "verify") == 0) {
        const char *name = NULL;
        int timeout = 15;
        for (int i = 2; i < argc; i++) {
            if (strcmp(argv[i], "-t") == 0 && i + 1 < argc) timeout = atoi(argv[++i]);
            else if (!name && argv[i][0] != '-') name = argv[i];
        }
        return cmd_verify(name, timeout);
    }
    if (strcmp(argv[1], "list") == 0) {
        return cmd_list();
    }
    if (strcmp(argv[1], "delete") == 0) {
        if (argc < 3) {
            fprintf(stderr, "usage: ft9366ctl delete <name>\n");
            return 1;
        }
        char err[256] = {0};
        if (ft_store_delete(argv[2], err, sizeof(err)) != 0) {
            fprintf(stderr, "%s\n", err);
            return 1;
        }
        printf("Deleted '%s'.\n", argv[2]);
        return 0;
    }

    print_help();
    return 1;
}
