/* pam_ft9366.c — Native macOS PAM module for FocalTech FT9366 (2808:a658) sudo auth.
 *
 * Safe fallback design:
 *   - Never blocks SSH/non-TTY sessions (immediately returns PAM_IGNORE).
 *   - Never locks out sudo: any error, missing sensor, missing template,
 *     Ctrl+C, keypress on TTY, timeout, or mismatch returns PAM_IGNORE so
 *     pam_opendirectory.so seamlessly prompts for the user's password.
 *   - Stores zero passwords; strictly verifies template file ownership & 0600 perms.
 *   - Up to 2 touch attempts within 10 seconds.
 */
#define PAM_SM_AUTH
#include <security/pam_appl.h>
#include <security/pam_modules.h>

#include "ft9366_macos.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <termios.h>
#include <unistd.h>

typedef struct {
    int ttyFd;
    volatile sig_atomic_t interrupted;
    bool keyPressed;
} PamCancelCtx;

static PamCancelCtx *gActiveCtx = NULL;

static void pam_sigint_handler(int sig) {
    (void)sig;
    if (gActiveCtx) gActiveCtx->interrupted = 1;
}

static bool pam_should_cancel(void *vctx) {
    PamCancelCtx *ctx = (PamCancelCtx *)vctx;
    if (!ctx) return false;
    if (ctx->interrupted) return true;
    if (ctx->ttyFd >= 0) {
        fd_set rfds;
        FD_ZERO(&rfds);
        FD_SET(ctx->ttyFd, &rfds);
        struct timeval tv = {.tv_sec = 0, .tv_usec = 0};
        if (select(ctx->ttyFd + 1, &rfds, NULL, NULL, &tv) > 0) {
            char ch = 0;
            (void)read(ctx->ttyFd, &ch, 1);
            ctx->keyPressed = true;
            return true;
        }
    }
    return false;
}

static void tty_msg(int ttyFd, const char *s) {
    if (ttyFd >= 0) {
        (void)write(ttyFd, s, strlen(s));
    }
}

PAM_EXTERN int pam_sm_authenticate(pam_handle_t *pamh, int flags,
                                   int argc, const char **argv) {
    (void)flags; (void)argc; (void)argv;

    /* Skip remote SSH sessions or non-interactive invocations. */
    if (getenv("SSH_CONNECTION") || getenv("SSH_TTY") || !isatty(STDIN_FILENO)) {
        return PAM_IGNORE;
    }

    const char *user = NULL;
    if (pam_get_user(pamh, &user, NULL) != PAM_SUCCESS || !user || !*user) {
        return PAM_IGNORE;
    }

    char names[16][64];
    FtTemplateSet sets[16];
    int nFingers = ft_store_load_all_for_user(user, names, sets, 16);
    if (nFingers <= 0) {
        return PAM_IGNORE;
    }

    char err[256] = {0};
    FtDevice *dev = ft_dev_open(err, sizeof(err));
    if (!dev) {
        for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);
        return PAM_IGNORE;
    }

    int ttyFd = open("/dev/tty", O_RDWR);
    struct termios oldTio, rawTio;
    bool hasTio = false;
    if (ttyFd >= 0 && tcgetattr(ttyFd, &oldTio) == 0) {
        rawTio = oldTio;
        rawTio.c_lflag &= ~(tcflag_t)(ICANON | ECHO);
        rawTio.c_cc[VMIN] = 0;
        rawTio.c_cc[VTIME] = 0;
        if (tcsetattr(ttyFd, TCSANOW, &rawTio) == 0) {
            hasTio = true;
        }
    }

    PamCancelCtx ctx = {.ttyFd = ttyFd, .interrupted = 0, .keyPressed = false};
    gActiveCtx = &ctx;

    struct sigaction sa, oldSa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = pam_sigint_handler;
    sigemptyset(&sa.sa_mask);
    bool hasSa = (sigaction(SIGINT, &sa, &oldSa) == 0);

    tty_msg(ttyFd, "Touch fingerprint sensor (or press any key for password)... ");

    int result = PAM_IGNORE;
    for (int attempt = 0; attempt < 3; attempt++) {
        FtTouchCapture cap;
        int rc = ft_dev_wait_touch_cb(dev, 8, pam_should_cancel, &ctx,
                                      &cap, err, sizeof(err));
        if (rc != 0) {
            break;
        }

        FtMatchResult best = {.score = 0, .ratio = 0.0f, .overlap = 0};
        if (cap.validTemplates > 0) {
            const char *matched = NULL;
            for (int i = 0; i < nFingers; i++) {
                FtMatchResult r;
                if (ft_match_capture(&cap, &sets[i], &r)) {
                    matched = names[i];
                    best = r;
                    break;
                }
                if (r.score > best.score || (r.score == best.score && r.ratio > best.ratio)) {
                    best = r;
                }
            }
            if (matched) {
                char okMsg[128];
                snprintf(okMsg, sizeof(okMsg), "OK (%s, score=%d ratio=%.2f)\n",
                         matched, best.score, best.ratio);
                tty_msg(ttyFd, okMsg);
                result = PAM_SUCCESS;
                break;
            }
        }

        if (attempt < 2) {
            char retryMsg[128];
            int maxKp = 0;
            for (int k = 0; k < cap.usedFrames; k++) {
                if (cap.keypoints[k] > maxKp) maxKp = cap.keypoints[k];
            }
            snprintf(retryMsg, sizeof(retryMsg),
                     "retry[f=%d kp=%d %d/%.2f]... ",
                     cap.usedFrames, maxKp, best.score, best.ratio);
            tty_msg(ttyFd, retryMsg);
            int rrc = ft_dev_wait_removal_cb(dev, 5, pam_should_cancel, &ctx,
                                             err, sizeof(err));
            if (rrc == 2 || rrc < 0) {
                break;
            }
        }
    }

    if (result != PAM_SUCCESS) {
        tty_msg(ttyFd, "\n");
    }

    if (hasSa) sigaction(SIGINT, &oldSa, NULL);
    gActiveCtx = NULL;
    if (hasTio) tcsetattr(ttyFd, TCSANOW, &oldTio);
    if (ttyFd >= 0) close(ttyFd);

    ft_dev_close(dev);
    for (int i = 0; i < nFingers; i++) ft_tset_free(&sets[i]);
    return result;
}

PAM_EXTERN int pam_sm_setcred(pam_handle_t *pamh, int flags,
                              int argc, const char **argv) {
    (void)pamh; (void)flags; (void)argc; (void)argv;
    return PAM_SUCCESS;
}

PAM_EXTERN int pam_sm_acct_mgmt(pam_handle_t *pamh, int flags,
                                int argc, const char **argv) {
    (void)pamh; (void)flags; (void)argc; (void)argv;
    return PAM_IGNORE;
}
