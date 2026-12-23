/* macOS native IOKit USB driver & template store for FocalTech FT9366 (2808:a658).
 *
 * Adapted for macOS from ilyamiro/ft9366-fingerprint (LGPL-2.1-or-later).
 * Uses native IOKit/usb/IOUSBLib.h — zero third-party library dependencies.
 */
#pragma once

#include "ft9366_match.h"
#include <signal.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#define FT_USB_VID      0x2808
#define FT_USB_PID      0xA658
#define FT_EP_OUT_NUM   1
#define FT_EP_IN_NUM    2
#define FT_FRAME_LEN    (FT_NPIX * 2)
#define FT_SKIP_FRAMES  1
#define FT_USE_FRAMES   3
#define FT_MAX_FRAMES   (FT_SKIP_FRAMES + FT_USE_FRAMES)
#define FT_MIN_KEYPOINTS 40
#define FT_ENROLL_STAGES_DEFAULT 12

typedef struct FtDevice FtDevice;

typedef struct {
    uint16_t vid;
    uint16_t pid;
    uint16_t bcdDevice;
    uint8_t  epOutPipe;
    uint8_t  epInPipe;
    uint16_t epOutMaxPkt;
    uint16_t epInMaxPkt;
    int      initFrames;
    double   refMean;
    bool     fingerOnRef;
    uint16_t idleFlag;
    uint16_t fdtZones[4];
    bool     haveFdtZones;
} FtDeviceInfo;

typedef struct {
    int        usedFrames;
    uint16_t   raw[FT_USE_FRAMES][FT_NPIX];
    uint8_t    img[FT_USE_FRAMES][FT_NPIX];
    FtTemplate tpl[FT_USE_FRAMES];
    int        keypoints[FT_USE_FRAMES];
    int        validTemplates;
} FtTouchCapture;

typedef struct {
    FtTemplate *items;
    size_t      count;
    size_t      cap;
} FtTemplateSet;

/* Device lifecycle (Stage A) */
FtDevice *ft_dev_open(char *errBuf, size_t errCap);
void      ft_dev_close(FtDevice *dev);
void      ft_dev_get_info(const FtDevice *dev, FtDeviceInfo *out);

typedef bool (*FtCancelCheckFn)(void *ctx);

/* Touch capture (Stage A)
 * Returns: 0 = touch captured, 1 = timeout, 2 = cancelled, -1 = USB/protocol error. */
int ft_dev_wait_touch(FtDevice *dev, int timeoutSec,
                      volatile sig_atomic_t *cancelFlag,
                      FtTouchCapture *out,
                      char *errBuf, size_t errCap);

int ft_dev_wait_touch_cb(FtDevice *dev, int timeoutSec,
                         FtCancelCheckFn cancelFn, void *cancelCtx,
                         FtTouchCapture *out,
                         char *errBuf, size_t errCap);

/* Wait until finger is lifted (2 consecutive clear polls). */
int ft_dev_wait_removal(FtDevice *dev, int timeoutSec,
                        volatile sig_atomic_t *cancelFlag,
                        char *errBuf, size_t errCap);

int ft_dev_wait_removal_cb(FtDevice *dev, int timeoutSec,
                           FtCancelCheckFn cancelFn, void *cancelCtx,
                           char *errBuf, size_t errCap);

/* Template set helpers & encrypted-permission local store (Stage B) */
void ft_tset_init(FtTemplateSet *s);
void ft_tset_free(FtTemplateSet *s);
bool ft_tset_push(FtTemplateSet *s, const FtTemplate *t);

/* Evaluates capture against template set, reporting best match stats. */
bool ft_match_capture(const FtTouchCapture *cap, const FtTemplateSet *set,
                      FtMatchResult *bestOut);

/* Local template store: ~/.local/share/asus-ft9366/fingers/<name>.fttpl (0600) */
bool ft_store_dir(char *buf, size_t cap);
bool ft_store_valid_name(const char *name);
int  ft_store_save(const char *name, const FtTemplateSet *set,
                   char *errBuf, size_t errCap);
int  ft_store_load(const char *name, FtTemplateSet *set,
                   char *errBuf, size_t errCap);
int  ft_store_delete(const char *name, char *errBuf, size_t errCap);
int  ft_store_list(char names[][64], int maxNames, size_t counts[]);

/* Load all valid enrolled fingers for a specific macOS username (for PAM/sudo).
 * Strictly verifies file ownership (pw_uid or root) and mode (not group/world writable).
 * Returns number of loaded fingers (0..maxFingers). */
int  ft_store_load_all_for_user(const char *username,
                                char names[][64],
                                FtTemplateSet sets[],
                                int maxFingers);

/* Prelogin service: a root-owned snapshot, never the live user enrollment. */
int ft_store_load_all_in_directory(const char *dir, uid_t owner,
                                  char names[][64], FtTemplateSet sets[],
                                  int maxFingers);
