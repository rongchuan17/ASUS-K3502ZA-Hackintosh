/* macOS native IOKit USB driver & template store for FocalTech FT9366 (2808:a658).
 *
 * Adapted for macOS from ilyamiro/ft9366-fingerprint (LGPL-2.1-or-later).
 */
#include "ft9366_macos.h"

typedef uint8_t guint8;
#include "ft9366_script.h"

#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOCFPlugIn.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/usb/IOUSBLib.h>

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <pwd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define FT_TIMEOUT_MS    3000
#define FT_CYCLE_MS      150
#define FT_FRAME_GAP_MS  60
#define FT_RESET_WAIT_MS 500
#define FT_FLAG_DOWN     0x0002

#define FT_FILE_MAGIC   "FT9366T1"
#define FT_FILE_MAGIC_N 8

struct FtDevice {
    IOUSBDeviceInterface300    **dev;
    IOUSBInterfaceInterface300 **intf;
    FtDeviceInfo info;
    uint8_t  reply[FT_FRAME_LEN];
    size_t   replyLen;
    uint8_t  frame[FT_FRAME_LEN];
    bool     haveFrame;
    uint16_t refA[FT_NPIX];
    uint16_t base[FT_NPIX];
    bool     collectRef;
};

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec / 1e9;
}

static void frame_to_u16(const uint8_t *raw, uint16_t *out) {
    for (int i = 0; i < FT_NPIX; i++) {
        out[i] = (uint16_t)(((uint16_t)raw[2 * i] << 8) | raw[2 * i + 1]);
    }
}

static double u16_mean(const uint16_t *v) {
    double s = 0.0;
    for (int i = 0; i < FT_NPIX; i++) s += (double)v[i];
    return s / (double)FT_NPIX;
}

static void set_err(char *buf, size_t cap, const char *fmt, ...) {
    if (!buf || cap == 0) return;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, cap, fmt, ap);
    va_end(ap);
}

static int usb_write_all(FtDevice *d, const uint8_t *data, size_t len,
                         char *errBuf, size_t errCap) {
    uint8_t *tmp = (uint8_t *)malloc(len ? len : 1);
    if (!tmp) {
        set_err(errBuf, errCap, "out of memory");
        return -1;
    }
    if (len) memcpy(tmp, data, len);
    IOReturn kr = (*d->intf)->WritePipeTO(d->intf, d->info.epOutPipe,
                                          tmp, (UInt32)len,
                                          FT_TIMEOUT_MS, FT_TIMEOUT_MS);
    free(tmp);
    if (kr != kIOReturnSuccess) {
        set_err(errBuf, errCap, "USB bulk write (%zu B) failed: 0x%08x", len, kr);
        return -1;
    }
    return 0;
}

static int usb_read_exact(FtDevice *d, uint8_t *dst, size_t len,
                          char *errBuf, size_t errCap) {
    size_t got = 0;
    while (got < len) {
        UInt32 chunk = (UInt32)(len - got);
        IOReturn kr = (*d->intf)->ReadPipeTO(d->intf, d->info.epInPipe,
                                             dst + got, &chunk,
                                             FT_TIMEOUT_MS, FT_TIMEOUT_MS);
        if (kr != kIOReturnSuccess) {
            set_err(errBuf, errCap, "USB bulk read (%zu/%zu B) failed: 0x%08x",
                    got, len, kr);
            return -1;
        }
        if (chunk == 0) {
            set_err(errBuf, errCap, "USB bulk read returned 0 bytes (%zu/%zu)",
                    got, len);
            return -1;
        }
        got += chunk;
    }
    return 0;
}

static void on_frame_received(FtDevice *d) {
    memcpy(d->frame, d->reply, FT_FRAME_LEN);
    d->haveFrame = true;
    if (!d->collectRef) return;

    /* The 3rd and 4th scans of the init sequence are empty-sensor frames. */
    if (d->info.initFrames == 2) {
        frame_to_u16(d->frame, d->refA);
    } else if (d->info.initFrames == 3) {
        uint16_t b[FT_NPIX];
        frame_to_u16(d->frame, b);
        for (int i = 0; i < FT_NPIX; i++) {
            d->base[i] = (uint16_t)(((uint32_t)d->refA[i] + (uint32_t)b[i]) / 2u);
        }
        d->info.refMean = u16_mean(d->base);
        d->info.fingerOnRef = (d->info.refMean < 1500.0);
    }
    d->info.initFrames++;
}

static int run_script(FtDevice *d, const uint8_t *script, size_t size,
                      char *errBuf, size_t errCap) {
    size_t pos = 0;
    d->haveFrame = false;
    d->replyLen = 0;
    bool expectingFdtRead = false;

    while (pos + 3 <= size) {
        uint8_t op = script[pos];
        size_t len = ((size_t)script[pos + 1] << 8) | (size_t)script[pos + 2];
        pos += 3;

        if (op == 0) {
            if (pos + len > size) {
                set_err(errBuf, errCap, "script truncated on write");
                return -1;
            }
            const uint8_t *cmd = script + pos;
            /* Track RD16 @80b8 n=4 so we capture this unit's real FDT zone baselines. */
            expectingFdtRead = (len == 6 && cmd[0] == 0x04 && cmd[1] == 0xfb &&
                                cmd[2] == 0x80 && cmd[3] == 0xb8 &&
                                cmd[4] == 0x00 && cmd[5] == 0x04);

            /* Dynamically patch WR16 @80b0 n=8 with this unit's live FDT baseline (-30). */
            if (d->info.haveFdtZones && len == 22 &&
                cmd[0] == 0x05 && cmd[1] == 0xfa &&
                cmd[2] == 0x80 && cmd[3] == 0xb0 &&
                cmd[4] == 0x00 && cmd[5] == 0x08) {
                uint8_t patched[22];
                memcpy(patched, cmd, 22);
                for (int z = 0; z < 4; z++) {
                    uint16_t base = d->info.fdtZones[z] > 30 ? (uint16_t)(d->info.fdtZones[z] - 30) : 0;
                    patched[6 + 2 * z]     = (uint8_t)(base >> 8);
                    patched[6 + 2 * z + 1] = (uint8_t)(base & 0xff);
                }
                if (usb_write_all(d, patched, len, errBuf, errCap) != 0)
                    return -1;
            } else {
                if (usb_write_all(d, cmd, len, errBuf, errCap) != 0)
                    return -1;
            }
            pos += len;
        } else if (op == 1) {
            if (len > sizeof(d->reply)) {
                set_err(errBuf, errCap, "script read length too large (%zu)", len);
                return -1;
            }
            if (usb_read_exact(d, d->reply, len, errBuf, errCap) != 0)
                return -1;
            d->replyLen = len;
            if (d->collectRef && expectingFdtRead && len == 8) {
                for (int z = 0; z < 4; z++) {
                    d->info.fdtZones[z] = (uint16_t)(((uint16_t)d->reply[2 * z] << 8) |
                                                     d->reply[2 * z + 1]);
                }
                d->info.haveFdtZones = true;
            }
            expectingFdtRead = false;
            if (len == FT_FRAME_LEN) on_frame_received(d);
        } else if (op == 2) {
            expectingFdtRead = false;
            usleep((useconds_t)(len * 1000u));
        } else {
            set_err(errBuf, errCap, "bad script opcode %u", op);
            return -1;
        }
    }
    return 0;
}

static int read_irq_flag(FtDevice *d, uint16_t *flagOut,
                         char *errBuf, size_t errCap) {
    if (run_script(d, ft9366_idle_script, sizeof(ft9366_idle_script),
                   errBuf, errCap) != 0) {
        return -1;
    }
    if (d->replyLen != 2) {
        set_err(errBuf, errCap, "idle reply length %zu != 2", d->replyLen);
        return -1;
    }
    *flagOut = (uint16_t)(((uint16_t)d->reply[0] << 8) | d->reply[1]);
    return 0;
}

static io_service_t find_usb_device(void) {
    CFMutableDictionaryRef match = IOServiceMatching(kIOUSBDeviceClassName);
    if (!match) return 0;

    int32_t vid = FT_USB_VID;
    int32_t pid = FT_USB_PID;
    CFNumberRef nVid = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &vid);
    CFNumberRef nPid = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &pid);
    CFDictionarySetValue(match, CFSTR(kUSBVendorID), nVid);
    CFDictionarySetValue(match, CFSTR(kUSBProductID), nPid);
    CFRelease(nVid);
    CFRelease(nPid);

    return IOServiceGetMatchingService(kIOMasterPortDefault, match);
}

FtDevice *ft_dev_open(char *errBuf, size_t errCap) {
    io_service_t usbSvc = find_usb_device();
    if (!usbSvc) {
        set_err(errBuf, errCap, "USB device %04x:%04x not found", FT_USB_VID, FT_USB_PID);
        return NULL;
    }

    IOCFPlugInInterface **plugIn = NULL;
    SInt32 score = 0;
    kern_return_t kr = IOCreatePlugInInterfaceForService(
        usbSvc, kIOUSBDeviceUserClientTypeID, kIOCFPlugInInterfaceID, &plugIn, &score);
    IOObjectRelease(usbSvc);
    if (kr != kIOReturnSuccess || !plugIn) {
        set_err(errBuf, errCap, "IOCreatePlugInInterfaceForService(dev) failed: 0x%08x", kr);
        return NULL;
    }

    IOUSBDeviceInterface300 **dev = NULL;
    HRESULT hr = (*plugIn)->QueryInterface(
        plugIn, CFUUIDGetUUIDBytes(kIOUSBDeviceInterfaceID300), (LPVOID *)&dev);
    (*plugIn)->Release(plugIn);
    if (hr != S_OK || !dev) {
        set_err(errBuf, errCap, "QueryInterface(IOUSBDeviceInterface300) failed: 0x%08x", (unsigned)hr);
        return NULL;
    }

    FtDevice *d = (FtDevice *)calloc(1, sizeof(FtDevice));
    if (!d) {
        (*dev)->Release(dev);
        set_err(errBuf, errCap, "out of memory");
        return NULL;
    }
    d->dev = dev;

    (*dev)->GetDeviceVendor(dev, &d->info.vid);
    (*dev)->GetDeviceProduct(dev, &d->info.pid);
    (*dev)->GetDeviceReleaseNumber(dev, &d->info.bcdDevice);

    kr = (*dev)->USBDeviceOpenSeize(dev);
    if (kr != kIOReturnSuccess) {
        kr = (*dev)->USBDeviceOpen(dev);
    }
    if (kr != kIOReturnSuccess) {
        set_err(errBuf, errCap, "USBDeviceOpen failed: 0x%08x (device busy or permission denied)", kr);
        ft_dev_close(d);
        return NULL;
    }

    /* Reset device for a clean RTS5811/FT9366 state (matching Linux driver). */
    IOReturn rkr = (*dev)->ResetDevice(dev);
    if (rkr == kIOReturnSuccess) {
        usleep(FT_RESET_WAIT_MS * 1000u);
    }

    UInt8 curCfg = 0;
    if ((*dev)->GetConfiguration(dev, &curCfg) != kIOReturnSuccess || curCfg != 1) {
        IOUSBConfigurationDescriptorPtr cfgDesc = NULL;
        if ((*dev)->GetConfigurationDescriptorPtr(dev, 0, &cfgDesc) == kIOReturnSuccess && cfgDesc) {
            (void)(*dev)->SetConfiguration(dev, cfgDesc->bConfigurationValue);
        } else {
            (void)(*dev)->SetConfiguration(dev, 1);
        }
    }

    IOUSBFindInterfaceRequest req;
    req.bInterfaceClass    = kIOUSBFindInterfaceDontCare;
    req.bInterfaceSubClass = kIOUSBFindInterfaceDontCare;
    req.bInterfaceProtocol = kIOUSBFindInterfaceDontCare;
    req.bAlternateSetting  = kIOUSBFindInterfaceDontCare;

    io_iterator_t it = 0;
    kr = (*dev)->CreateInterfaceIterator(dev, &req, &it);
    if (kr != kIOReturnSuccess || !it) {
        set_err(errBuf, errCap, "CreateInterfaceIterator failed: 0x%08x", kr);
        ft_dev_close(d);
        return NULL;
    }

    io_service_t intfSvc = IOIteratorNext(it);
    IOObjectRelease(it);
    if (!intfSvc) {
        set_err(errBuf, errCap, "no USB interface 0 found");
        ft_dev_close(d);
        return NULL;
    }

    IOCFPlugInInterface **iPlug = NULL;
    kr = IOCreatePlugInInterfaceForService(
        intfSvc, kIOUSBInterfaceUserClientTypeID, kIOCFPlugInInterfaceID, &iPlug, &score);
    IOObjectRelease(intfSvc);
    if (kr != kIOReturnSuccess || !iPlug) {
        set_err(errBuf, errCap, "IOCreatePlugInInterfaceForService(intf) failed: 0x%08x", kr);
        ft_dev_close(d);
        return NULL;
    }

    IOUSBInterfaceInterface300 **intf = NULL;
    hr = (*iPlug)->QueryInterface(
        iPlug, CFUUIDGetUUIDBytes(kIOUSBInterfaceInterfaceID300), (LPVOID *)&intf);
    (*iPlug)->Release(iPlug);
    if (hr != S_OK || !intf) {
        set_err(errBuf, errCap, "QueryInterface(IOUSBInterfaceInterface300) failed: 0x%08x", (unsigned)hr);
        ft_dev_close(d);
        return NULL;
    }
    d->intf = intf;

    kr = (*intf)->USBInterfaceOpenSeize(intf);
    if (kr != kIOReturnSuccess) {
        kr = (*intf)->USBInterfaceOpen(intf);
    }
    if (kr != kIOReturnSuccess) {
        set_err(errBuf, errCap, "USBInterfaceOpen failed: 0x%08x", kr);
        ft_dev_close(d);
        return NULL;
    }

    UInt8 numEps = 0;
    if ((*intf)->GetNumEndpoints(intf, &numEps) != kIOReturnSuccess) {
        set_err(errBuf, errCap, "GetNumEndpoints failed");
        ft_dev_close(d);
        return NULL;
    }

    for (UInt8 p = 1; p <= numEps; p++) {
        UInt8 dir = 0, num = 0, xfer = 0, interval = 0;
        UInt16 maxPkt = 0;
        if ((*intf)->GetPipeProperties(intf, p, &dir, &num, &xfer, &maxPkt, &interval) == kIOReturnSuccess) {
            if (xfer == kUSBBulk && dir == kUSBOut && num == FT_EP_OUT_NUM) {
                d->info.epOutPipe = p;
                d->info.epOutMaxPkt = maxPkt;
            } else if (xfer == kUSBBulk && dir == kUSBIn && num == FT_EP_IN_NUM) {
                d->info.epInPipe = p;
                d->info.epInMaxPkt = maxPkt;
            }
        }
    }

    if (!d->info.epOutPipe || !d->info.epInPipe) {
        set_err(errBuf, errCap, "bulk endpoints EP01-OUT/EP82-IN not found (numEps=%u)", numEps);
        ft_dev_close(d);
        return NULL;
    }

    (void)(*intf)->ClearPipeStallBothEnds(intf, d->info.epOutPipe);
    (void)(*intf)->ClearPipeStallBothEnds(intf, d->info.epInPipe);

    d->collectRef = true;
    d->info.initFrames = 0;
    if (run_script(d, ft9366_init_script, sizeof(ft9366_init_script), errBuf, errCap) != 0) {
        ft_dev_close(d);
        return NULL;
    }
    d->collectRef = false;

    if (d->info.initFrames < 4) {
        set_err(errBuf, errCap, "sensor init incomplete (got %d frames, need 4)", d->info.initFrames);
        ft_dev_close(d);
        return NULL;
    }
    (void)read_irq_flag(d, &d->info.idleFlag, errBuf, errCap);
    return d;
}

void ft_dev_close(FtDevice *d) {
    if (!d) return;
    if (d->intf) {
        (*d->intf)->USBInterfaceClose(d->intf);
        (*d->intf)->Release(d->intf);
        d->intf = NULL;
    }
    if (d->dev) {
        (*d->dev)->USBDeviceClose(d->dev);
        (*d->dev)->Release(d->dev);
        d->dev = NULL;
    }
    free(d);
}

void ft_dev_get_info(const FtDevice *d, FtDeviceInfo *out) {
    if (d && out) *out = d->info;
}

static bool sig_flag_check(void *ctx) {
    volatile sig_atomic_t *f = (volatile sig_atomic_t *)ctx;
    return f && (*f != 0);
}

int ft_dev_wait_touch(FtDevice *d, int timeoutSec,
                      volatile sig_atomic_t *cancelFlag,
                      FtTouchCapture *out,
                      char *errBuf, size_t errCap) {
    return ft_dev_wait_touch_cb(d, timeoutSec,
                                cancelFlag ? sig_flag_check : NULL,
                                (void *)cancelFlag,
                                out, errBuf, errCap);
}

int ft_dev_wait_touch_cb(FtDevice *d, int timeoutSec,
                         FtCancelCheckFn cancelFn, void *cancelCtx,
                         FtTouchCapture *out,
                         char *errBuf, size_t errCap) {
    if (!d || !out) return -1;
    memset(out, 0, sizeof(*out));
    double deadline = (timeoutSec > 0) ? (now_sec() + (double)timeoutSec) : 0.0;

    for (;;) {
        if (cancelFn && cancelFn(cancelCtx)) return 2;
        if (deadline > 0.0 && now_sec() >= deadline) return 1;

        uint16_t flag = 0;
        if (read_irq_flag(d, &flag, errBuf, errCap) != 0) return -1;

        if (!(flag & FT_FLAG_DOWN)) {
            usleep(FT_CYCLE_MS * 1000u);
            continue;
        }

        int frames = 0;
        int used = 0;
        uint16_t firstFrame[FT_NPIX];
        bool haveFirst = false;
        while (frames < FT_MAX_FRAMES) {
            if (cancelFn && cancelFn(cancelCtx)) return 2;
            if (run_script(d, ft9366_scan_script, sizeof(ft9366_scan_script),
                           errBuf, errCap) != 0) {
                return -1;
            }
            if (!d->haveFrame) {
                set_err(errBuf, errCap, "scan returned no image");
                return -1;
            }
            if (frames == 0) {
                frame_to_u16(d->frame, firstFrame);
                haveFirst = true;
            }
            if (frames >= FT_SKIP_FRAMES && used < FT_USE_FRAMES) {
                frame_to_u16(d->frame, out->raw[used]);
                used++;
            }
            frames++;

            if (frames < FT_MAX_FRAMES) {
                uint16_t f2 = 0;
                if (read_irq_flag(d, &f2, errBuf, errCap) != 0) return -1;
                if (!(f2 & FT_FLAG_DOWN)) break;
                usleep(FT_FRAME_GAP_MS * 1000u);
            }
        }

        if (used == 0 && haveFirst) {
            /* Quick tap: fall back to the first captured frame instead of silently dropping. */
            memcpy(out->raw[0], firstFrame, sizeof(firstFrame));
            used = 1;
        }
        if (used == 0) {
            usleep(FT_CYCLE_MS * 1000u);
            continue;
        }

        out->usedFrames = used;
        out->validTemplates = 0;
        for (int k = 0; k < used; k++) {
            ft_convert_image(out->raw[k], d->base, out->img[k]);
            int nk = ft_template_build(out->img[k], &out->tpl[k]);
            out->keypoints[k] = nk;
            if (nk >= FT_MIN_KEYPOINTS) out->validTemplates++;
        }
        return 0;
    }
}

int ft_dev_wait_removal(FtDevice *d, int timeoutSec,
                        volatile sig_atomic_t *cancelFlag,
                        char *errBuf, size_t errCap) {
    return ft_dev_wait_removal_cb(d, timeoutSec,
                                  cancelFlag ? sig_flag_check : NULL,
                                  (void *)cancelFlag,
                                  errBuf, errCap);
}

int ft_dev_wait_removal_cb(FtDevice *d, int timeoutSec,
                           FtCancelCheckFn cancelFn, void *cancelCtx,
                           char *errBuf, size_t errCap) {
    if (!d) return -1;
    double deadline = (timeoutSec > 0) ? (now_sec() + (double)timeoutSec) : 0.0;
    int clear = 0;

    for (;;) {
        if (cancelFn && cancelFn(cancelCtx)) return 2;
        if (deadline > 0.0 && now_sec() >= deadline) return 1;

        uint16_t flag = 0;
        if (read_irq_flag(d, &flag, errBuf, errCap) != 0) return -1;
        if (flag & FT_FLAG_DOWN) {
            clear = 0;
        } else {
            clear++;
            if (clear >= 2) return 0;
        }
        usleep(FT_CYCLE_MS * 1000u);
    }
}

/* -------------------------------------------------------------------------
 * Template set & matcher wrapper
 * ------------------------------------------------------------------------- */

void ft_tset_init(FtTemplateSet *s) {
    s->items = NULL;
    s->count = 0;
    s->cap = 0;
}

void ft_tset_free(FtTemplateSet *s) {
    if (!s) return;
    free(s->items);
    s->items = NULL;
    s->count = 0;
    s->cap = 0;
}

bool ft_tset_push(FtTemplateSet *s, const FtTemplate *t) {
    if (s->count == s->cap) {
        size_t ncap = s->cap ? s->cap * 2 : 36;
        FtTemplate *ni = (FtTemplate *)realloc(s->items, ncap * sizeof(FtTemplate));
        if (!ni) return false;
        s->items = ni;
        s->cap = ncap;
    }
    s->items[s->count++] = *t;
    return true;
}

bool ft_match_capture(const FtTouchCapture *cap, const FtTemplateSet *set,
                      FtMatchResult *bestOut) {
    FtMatchResult best = {.score = 0, .ratio = 0.0f, .overlap = 0};
    bool matched = false;

    for (size_t i = 0; i < set->count; i++) {
        for (int k = 0; k < cap->usedFrames; k++) {
            if (cap->keypoints[k] < FT_MIN_KEYPOINTS) continue;
            FtMatchResult r;
            ft_compare(&cap->tpl[k], &set->items[i], &r);
            bool better = (r.score > best.score) ||
                          (r.score == best.score && r.ratio > best.ratio);
            if (better) best = r;
            if (ft_is_match(&r)) {
                matched = true;
                best = r;
                if (bestOut) *bestOut = best;
                return true;
            }
        }
    }
    if (bestOut) *bestOut = best;
    return matched;
}

/* -------------------------------------------------------------------------
 * Local template store: ~/.local/share/asus-ft9366/fingers/<name>.fttpl
 * ------------------------------------------------------------------------- */

static bool ensure_dir(const char *path, mode_t mode) {
    struct stat st;
    if (stat(path, &st) == 0 && S_ISDIR(st.st_mode)) return true;
    return mkdir(path, mode) == 0;
}

bool ft_store_dir(char *buf, size_t cap) {
    struct passwd *pw = getpwuid(getuid());
    const char *home = (pw && pw->pw_dir) ? pw->pw_dir : getenv("HOME");
    if (!home || !*home) return false;

    char p1[512], p2[512], p3[512];
    snprintf(p1, sizeof(p1), "%s/.local", home);
    snprintf(p2, sizeof(p2), "%s/.local/share", home);
    snprintf(p3, sizeof(p3), "%s/.local/share/asus-ft9366", home);
    snprintf(buf, cap, "%s/.local/share/asus-ft9366/fingers", home);

    (void)ensure_dir(p1, 0755);
    (void)ensure_dir(p2, 0755);
    if (!ensure_dir(p3, 0700)) return false;
    (void)chmod(p3, 0700);
    if (!ensure_dir(buf, 0700)) return false;
    (void)chmod(buf, 0700);
    return true;
}

bool ft_store_valid_name(const char *name) {
    if (!name || !*name) return false;
    size_t len = strlen(name);
    if (len > 48) return false;
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)name[i];
        bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '-' || c == '_';
        if (!ok) return false;
    }
    return true;
}

int ft_store_save(const char *name, const FtTemplateSet *set,
                  char *errBuf, size_t errCap) {
    if (!ft_store_valid_name(name)) {
        set_err(errBuf, errCap, "invalid finger name (use letters, digits, -, _)");
        return -1;
    }
    char dir[512];
    if (!ft_store_dir(dir, sizeof(dir))) {
        set_err(errBuf, errCap, "failed to create template directory");
        return -1;
    }
    char tmpPath[600], finalPath[600];
    snprintf(tmpPath, sizeof(tmpPath), "%s/%s.fttpl.tmp", dir, name);
    snprintf(finalPath, sizeof(finalPath), "%s/%s.fttpl", dir, name);

    int fd = open(tmpPath, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) {
        set_err(errBuf, errCap, "open %s failed: %s", tmpPath, strerror(errno));
        return -1;
    }

    uint8_t hdr[12];
    memcpy(hdr, FT_FILE_MAGIC, FT_FILE_MAGIC_N);
    uint32_t cnt = (uint32_t)set->count;
    hdr[8]  = (uint8_t)(cnt & 0xffu);
    hdr[9]  = (uint8_t)((cnt >> 8) & 0xffu);
    hdr[10] = (uint8_t)((cnt >> 16) & 0xffu);
    hdr[11] = (uint8_t)((cnt >> 24) & 0xffu);

    uint8_t *packed = (uint8_t *)malloc(FT_TEMPLATE_PACKED_SIZE);
    if (!packed) {
        close(fd);
        unlink(tmpPath);
        set_err(errBuf, errCap, "out of memory");
        return -1;
    }

    bool ok = (write(fd, hdr, sizeof(hdr)) == (ssize_t)sizeof(hdr));
    for (size_t i = 0; ok && i < set->count; i++) {
        ft_template_pack(&set->items[i], packed);
        if (write(fd, packed, FT_TEMPLATE_PACKED_SIZE) != FT_TEMPLATE_PACKED_SIZE)
            ok = false;
    }
    free(packed);
    if (ok && fsync(fd) != 0) ok = false;
    close(fd);

    if (!ok) {
        unlink(tmpPath);
        set_err(errBuf, errCap, "failed to write template file");
        return -1;
    }
    if (rename(tmpPath, finalPath) != 0) {
        unlink(tmpPath);
        set_err(errBuf, errCap, "rename failed: %s", strerror(errno));
        return -1;
    }
    (void)chmod(finalPath, 0600);
    return 0;
}

int ft_store_load(const char *name, FtTemplateSet *set,
                  char *errBuf, size_t errCap) {
    if (!ft_store_valid_name(name)) {
        set_err(errBuf, errCap, "invalid finger name");
        return -1;
    }
    char dir[512], path[600];
    if (!ft_store_dir(dir, sizeof(dir))) {
        set_err(errBuf, errCap, "cannot locate template directory");
        return -1;
    }
    snprintf(path, sizeof(path), "%s/%s.fttpl", dir, name);

    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        set_err(errBuf, errCap, "finger '%s' not found", name);
        return -1;
    }

    uint8_t hdr[12];
    if (read(fd, hdr, sizeof(hdr)) != (ssize_t)sizeof(hdr) ||
        memcmp(hdr, FT_FILE_MAGIC, FT_FILE_MAGIC_N) != 0) {
        close(fd);
        set_err(errBuf, errCap, "corrupt template header for '%s'", name);
        return -1;
    }
    uint32_t cnt = (uint32_t)hdr[8] | ((uint32_t)hdr[9] << 8) |
                   ((uint32_t)hdr[10] << 16) | ((uint32_t)hdr[11] << 24);
    if (cnt > 256) {
        close(fd);
        set_err(errBuf, errCap, "unreasonable template count %u", cnt);
        return -1;
    }

    uint8_t *packed = (uint8_t *)malloc(FT_TEMPLATE_PACKED_SIZE);
    if (!packed) {
        close(fd);
        set_err(errBuf, errCap, "out of memory");
        return -1;
    }

    ft_tset_init(set);
    for (uint32_t i = 0; i < cnt; i++) {
        if (read(fd, packed, FT_TEMPLATE_PACKED_SIZE) != FT_TEMPLATE_PACKED_SIZE) {
            free(packed);
            close(fd);
            ft_tset_free(set);
            set_err(errBuf, errCap, "truncated template file");
            return -1;
        }
        FtTemplate t;
        if (ft_template_unpack(packed, FT_TEMPLATE_PACKED_SIZE, &t) == 0) {
            ft_tset_push(set, &t);
        }
    }
    free(packed);
    close(fd);
    return 0;
}

int ft_store_delete(const char *name, char *errBuf, size_t errCap) {
    if (!ft_store_valid_name(name)) {
        set_err(errBuf, errCap, "invalid finger name");
        return -1;
    }
    char dir[512], path[600];
    if (!ft_store_dir(dir, sizeof(dir))) return -1;
    snprintf(path, sizeof(path), "%s/%s.fttpl", dir, name);
    if (unlink(path) != 0) {
        set_err(errBuf, errCap, "delete '%s' failed: %s", name, strerror(errno));
        return -1;
    }
    return 0;
}

int ft_store_list(char names[][64], int maxNames, size_t counts[]) {
    char dir[512];
    if (!ft_store_dir(dir, sizeof(dir))) return 0;
    DIR *dp = opendir(dir);
    if (!dp) return 0;

    int n = 0;
    struct dirent *de;
    while ((de = readdir(dp)) != NULL && n < maxNames) {
        size_t len = strlen(de->d_name);
        if (len <= 6 || strcmp(de->d_name + len - 6, ".fttpl") != 0) continue;
        size_t baseLen = len - 6;
        if (baseLen >= 64) continue;
        memcpy(names[n], de->d_name, baseLen);
        names[n][baseLen] = '\0';

        if (counts) {
            char path[600];
            snprintf(path, sizeof(path), "%s/%s", dir, de->d_name);
            int fd = open(path, O_RDONLY);
            size_t c = 0;
            if (fd >= 0) {
                uint8_t hdr[12];
                if (read(fd, hdr, sizeof(hdr)) == 12 &&
                    memcmp(hdr, FT_FILE_MAGIC, FT_FILE_MAGIC_N) == 0) {
                    c = (size_t)hdr[8] | ((size_t)hdr[9] << 8) |
                        ((size_t)hdr[10] << 16) | ((size_t)hdr[11] << 24);
                }
                close(fd);
            }
            counts[n] = c;
        }
        n++;
    }
    closedir(dp);
    return n;
}

static int load_template_file_checked(const char *path, uid_t allowedUid,
                                      FtTemplateSet *set) {
    int fd = open(path, O_RDONLY | O_NOFOLLOW);
    if (fd < 0) return -1;

    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISREG(st.st_mode)) {
        close(fd);
        return -1;
    }
    if (st.st_uid != allowedUid && st.st_uid != 0) {
        close(fd);
        return -1;
    }
    if ((st.st_mode & 0022) != 0) {
        close(fd);
        return -1;
    }

    uint8_t hdr[12];
    if (read(fd, hdr, sizeof(hdr)) != (ssize_t)sizeof(hdr) ||
        memcmp(hdr, FT_FILE_MAGIC, FT_FILE_MAGIC_N) != 0) {
        close(fd);
        return -1;
    }
    uint32_t cnt = (uint32_t)hdr[8] | ((uint32_t)hdr[9] << 8) |
                   ((uint32_t)hdr[10] << 16) | ((uint32_t)hdr[11] << 24);
    if (cnt == 0 || cnt > 256) {
        close(fd);
        return -1;
    }

    uint8_t *packed = (uint8_t *)malloc(FT_TEMPLATE_PACKED_SIZE);
    if (!packed) {
        close(fd);
        return -1;
    }

    ft_tset_init(set);
    for (uint32_t i = 0; i < cnt; i++) {
        if (read(fd, packed, FT_TEMPLATE_PACKED_SIZE) != FT_TEMPLATE_PACKED_SIZE) {
            free(packed);
            close(fd);
            ft_tset_free(set);
            return -1;
        }
        FtTemplate t;
        if (ft_template_unpack(packed, FT_TEMPLATE_PACKED_SIZE, &t) == 0) {
            ft_tset_push(set, &t);
        }
    }
    free(packed);
    close(fd);
    if (set->count == 0) {
        ft_tset_free(set);
        return -1;
    }
    return 0;
}

int ft_store_load_all_for_user(const char *username,
                               char names[][64],
                               FtTemplateSet sets[],
                               int maxFingers) {
    if (!username || !*username || maxFingers <= 0) return 0;
    struct passwd *pw = getpwnam(username);
    if (!pw || !pw->pw_dir) return 0;

    char dir[512];
    snprintf(dir, sizeof(dir), "%s/.local/share/asus-ft9366/fingers", pw->pw_dir);
    return ft_store_load_all_in_directory(dir, pw->pw_uid, names, sets, maxFingers);
}

int ft_store_load_all_in_directory(const char *dir, uid_t owner,
                                  char names[][64], FtTemplateSet sets[],
                                  int maxFingers) {
    if (!dir || maxFingers <= 0) return 0;
    struct stat dst;
    if (lstat(dir, &dst) != 0 || !S_ISDIR(dst.st_mode)) return 0;
    if ((dst.st_uid != owner && dst.st_uid != 0) || (dst.st_mode & 0022) != 0)
        return 0;

    DIR *dp = opendir(dir);
    if (!dp) return 0;

    int n = 0;
    struct dirent *de;
    while ((de = readdir(dp)) != NULL && n < maxFingers) {
        size_t len = strlen(de->d_name);
        if (len <= 6 || strcmp(de->d_name + len - 6, ".fttpl") != 0) continue;
        size_t baseLen = len - 6;
        if (baseLen == 0 || baseLen >= 64) continue;

        char path[600];
        snprintf(path, sizeof(path), "%s/%s", dir, de->d_name);
        if (load_template_file_checked(path, owner, &sets[n]) == 0) {
            memcpy(names[n], de->d_name, baseLen);
            names[n][baseLen] = '\0';
            n++;
        }
    }
    closedir(dp);
    return n;
}
