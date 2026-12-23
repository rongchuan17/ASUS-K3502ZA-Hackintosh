#!/bin/sh
# Local Linux inventory only. Does not install packages or contact the target.
set -u
umask 077

if [ "$(uname -s)" != Linux ]; then
    echo 'Run this script on the second computer running Linux.' >&2
    exit 2
fi

ASUS_DEBUG_OUT=$(mktemp -d "${TMPDIR:-/tmp}/asus-debug-host.XXXXXX") || exit 1

capture() {
    ASUS_DEBUG_LABEL=$1
    shift
    "$@" >"$ASUS_DEBUG_OUT/$ASUS_DEBUG_LABEL.stdout" 2>"$ASUS_DEBUG_OUT/$ASUS_DEBUG_LABEL.stderr"
    ASUS_DEBUG_RC=$?
    printf '%s\n' "$ASUS_DEBUG_RC" >"$ASUS_DEBUG_OUT/$ASUS_DEBUG_LABEL.rc"
}

capture platform uname -srm
if [ -r /etc/os-release ]; then
    capture distribution cat /etc/os-release
fi

if command -v ip >/dev/null 2>&1; then
    capture interfaces ip -brief link
    capture addresses ip -brief address
else
    printf '%s\n' 'ip command unavailable' >"$ASUS_DEBUG_OUT/interfaces.unavailable"
fi

ASUS_DEBUG_LLDB=''
for ASUS_DEBUG_TOOL in lldb lldb-21 lldb-20 lldb-19 lldb-18 lldb-17 lldb-16; do
    if command -v "$ASUS_DEBUG_TOOL" >/dev/null 2>&1; then
        ASUS_DEBUG_LLDB=$(command -v "$ASUS_DEBUG_TOOL")
        break
    fi
done

if [ -n "$ASUS_DEBUG_LLDB" ]; then
    printf '%s\n' "$ASUS_DEBUG_LLDB" >"$ASUS_DEBUG_OUT/lldb.path"
    # -x skips local init files; no target, connection, breakpoint or process.
    capture lldb-help "$ASUS_DEBUG_LLDB" -x --batch \
        -o version -o 'help kdp-remote'
    # The alias exists even in some builds without the actual KDP plugin.
    capture lldb-kdp-settings "$ASUS_DEBUG_LLDB" -x --batch \
        -o 'settings show plugin.process.kdp-remote.packet-timeout'
    capture lldb-kdp-log "$ASUS_DEBUG_LLDB" -x --batch \
        -o 'log list kdp-remote'
else
    printf '%s\n' 'LLDB unavailable; no package was installed.' >"$ASUS_DEBUG_OUT/lldb.unavailable"
fi

if command -v tcpdump >/dev/null 2>&1; then
    capture tcpdump-version tcpdump --version
else
    printf '%s\n' 'tcpdump unavailable' >"$ASUS_DEBUG_OUT/tcpdump.unavailable"
fi

printf '\nSaved local inventory: %s\n' "$ASUS_DEBUG_OUT"
printf '%s\n' 'No network configuration, target connection, power action or package installation was performed.'
printf '\n--- Linux ---\n'
cat "$ASUS_DEBUG_OUT/platform.stdout"
if [ -f "$ASUS_DEBUG_OUT/distribution.stdout" ]; then
    sed -n '/^PRETTY_NAME=/p' "$ASUS_DEBUG_OUT/distribution.stdout"
fi
printf '\n--- Interfaces ---\n'
if [ -f "$ASUS_DEBUG_OUT/addresses.stdout" ]; then
    cat "$ASUS_DEBUG_OUT/addresses.stdout"
else
    cat "$ASUS_DEBUG_OUT/interfaces.unavailable"
fi
printf '\n--- LLDB ---\n'
if [ -f "$ASUS_DEBUG_OUT/lldb-help.stdout" ]; then
    cat "$ASUS_DEBUG_OUT/lldb-help.stdout"
    cat "$ASUS_DEBUG_OUT/lldb-help.stderr"
    printf 'LLDB command exit status: '
    cat "$ASUS_DEBUG_OUT/lldb-help.rc"
    printf '\n--- Actual KDP plugin settings and log channel ---\n'
    cat "$ASUS_DEBUG_OUT/lldb-kdp-settings.stdout"
    cat "$ASUS_DEBUG_OUT/lldb-kdp-settings.stderr"
    cat "$ASUS_DEBUG_OUT/lldb-kdp-log.stdout"
    cat "$ASUS_DEBUG_OUT/lldb-kdp-log.stderr"
else
    cat "$ASUS_DEBUG_OUT/lldb.unavailable"
fi
