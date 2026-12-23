#include <assert.h>
#include <stdio.h>
#include <stdlib.h>

#define v9av1_ctor v9av1_ctor_unused_in_unit_test
#include "../source/v9av1_autoload_v6_1.c"
#undef v9av1_ctor

static int hdr10_allowed(const char *prog) {
    return !(is_common_denied_process(prog) && !is_hdr10_sync_allowed_loginwindow(prog));
}

static int mtl_or_av1_allowed(const char *prog) {
    if (prog && strcmp(prog, "WindowServer") == 0) return 0;
    return !is_common_denied_process(prog);
}

int main(void) {
    assert(v9av1_autoload_version() == 6);

    // 1. loginwindow: hdr10sync ALLOWED, mtlinitfix/AV1/encoders DENIED
    unsetenv("V9HDR10_LOGINWINDOW_DISABLE");
    assert(is_common_denied_process("loginwindow") == 1);
    assert(is_hdr10_sync_allowed_loginwindow("loginwindow") == 1);
    assert(hdr10_allowed("loginwindow") == 1);
    assert(mtl_or_av1_allowed("loginwindow") == 0);

    // 2. loginwindow kill-switch disables loginwindow hdr10sync
    setenv("V9HDR10_LOGINWINDOW_DISABLE", "1", 1);
    assert(is_hdr10_sync_allowed_loginwindow("loginwindow") == 0);
    assert(hdr10_allowed("loginwindow") == 0);
    unsetenv("V9HDR10_LOGINWINDOW_DISABLE");

    // 3. Other system daemons remain denied for everything
    const char *denied[] = {"launchd", "Dock", "ControlCenter", "NotificationCenter", "SystemUIServer", "tccd", NULL};
    for (int i = 0; denied[i]; i++) {
        assert(hdr10_allowed(denied[i]) == 0);
        assert(mtl_or_av1_allowed(denied[i]) == 0);
    }

    // 4. WindowServer stays excluded from mtl/AV1/encoders (and excludes itself in libv9hdr10sync)
    assert(mtl_or_av1_allowed("WindowServer") == 0);

    // 5. Regular apps remain allowed for all
    const char *apps[] = {"Safari", "WallpaperAerialsExtension", "Codex", "Finder", NULL};
    for (int i = 0; apps[i]; i++) {
        assert(hdr10_allowed(apps[i]) == 1);
        assert(mtl_or_av1_allowed(apps[i]) == 1);
    }

    printf("AUTOLOAD_V6_1_UNIT_TESTS_PASS (version=%d)\n", v9av1_autoload_version());
    return 0;
}
