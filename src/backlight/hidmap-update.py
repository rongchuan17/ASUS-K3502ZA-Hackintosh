#!/usr/bin/env python3
"""Clean up broken F6/F7 -> Consumer:Illumination(0x35) hidutil mappings.

Why:
  macOS IOHIDSystem does NOT translate Consumer Page 0x0C Usage 0x35
  (0xC00000035 = 51539607605) into an NX_SYSDEFINED event, so mapping F6/F7
  to 0xC00000035 silently drops the keypress completely.

  Instead, we keep F1-F5 untouched in ~/Library/LaunchAgents/local.asus.f1-mute.plist
  and let ASUS键盘背光.app intercept unmodified F6 (keycode 97) / F7 (keycode 98)
  via an active CGEventTap (returning NULL so apps never receive "^[[17~").
"""
import json
import os
import plistlib
import pwd
import shutil
import subprocess
import sys
from pathlib import Path

REMOVE_SRCS = {
    30064771135,  # 0x70000003F F6
    30064771136,  # 0x700000040 F7
}
BROKEN_DST = 51539607605  # 0xC00000035

REAL_HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
PLIST = REAL_HOME / "Library/LaunchAgents/local.asus.f1-mute.plist"
BACKUP = REAL_HOME / "Library/LaunchAgents/local.asus.f1-mute.plist.bak-kbl-clean"
OLD_FALLBACK = REAL_HOME / "Library/LaunchAgents/local.asus.f7-backlight-map.plist"


def mapping_arg(entries):
    return json.dumps({"UserKeyMapping": entries}, separators=(",", ":"))


def restart_agent(path):
    uid = subprocess.check_output(["id", "-u"]).decode().strip()
    label = plistlib.loads(Path(path).read_bytes()).get("Label", "")
    if label:
        kicked = subprocess.run(
            ["launchctl", "kickstart", "-k", f"gui/{uid}/{label}"],
            capture_output=True)
        if kicked.returncode == 0:
            return
    subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(path)],
                   capture_output=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(path)],
                   capture_output=True)


def apply_now(entries):
    subprocess.run(["/usr/bin/hidutil", "property", "--set",
                    mapping_arg(entries)], check=True)


def main():
    if OLD_FALLBACK.exists():
        uid = subprocess.check_output(["id", "-u"]).decode().strip()
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(OLD_FALLBACK)],
                       capture_output=True)
        OLD_FALLBACK.unlink(missing_ok=True)

    if not PLIST.exists():
        print("f1-mute plist not found; nothing to clean")
        return 0

    with PLIST.open("rb") as f:
        pl = plistlib.load(f)
    args = pl.get("ProgramArguments", [])
    idx = next((i for i, a in enumerate(args)
                if isinstance(a, str) and "UserKeyMapping" in a), None)
    if idx is None:
        print("no UserKeyMapping found in f1-mute plist", file=sys.stderr)
        return 1

    entries = json.loads(args[idx]).get("UserKeyMapping", [])
    kept = [
        e for e in entries
        if not (e.get("HIDKeyboardModifierMappingSrc") in REMOVE_SRCS
                and e.get("HIDKeyboardModifierMappingDst") == BROKEN_DST)
    ]

    if len(kept) == len(entries):
        apply_now(kept)
        print(f"f1-mute already clean ({len(kept)} entries preserved: F1-F5); re-applied live")
        return 0

    shutil.copy2(PLIST, BACKUP)
    args[idx] = mapping_arg(kept)
    pl["ProgramArguments"] = args
    with PLIST.open("wb") as f:
        plistlib.dump(pl, f)
    restart_agent(PLIST)
    apply_now(kept)
    print(f"removed {len(entries) - len(kept)} broken F6/F7 mapping(s); "
          f"{len(kept)} entries (F1-F5) preserved and applied. backup: {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
