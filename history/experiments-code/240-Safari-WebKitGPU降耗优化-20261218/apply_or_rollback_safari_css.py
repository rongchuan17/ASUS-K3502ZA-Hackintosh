#!/usr/bin/env python3
"""Apply / rollback / status for 240 Safari GPU-saver user stylesheet.

Touches ONLY UserStyleSheetEnabled and UserStyleSheetLocationURLString in
Safari's preferences plist (does NOT change 120Hz / 60fps flag or any driver/system file).
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CSS_PATH = BASE_DIR / "safari-gpu-saver.css"
STATE_FILE = BASE_DIR / "rollback_state.json"
SAFARI_PLIST = Path.home() / "Library/Containers/com.apple.Safari/Data/Library/Preferences/com.apple.Safari.plist"


def read_pref(key: str):
    res = subprocess.run(
        ["defaults", "read", str(SAFARI_PLIST), key],
        capture_output=True,
        text=True,
    )
    return res.stdout.strip() if res.returncode == 0 else None


def write_pref(key: str, val_type: str, value: str) -> None:
    subprocess.run(
        ["defaults", "write", str(SAFARI_PLIST), key, val_type, value],
        check=True,
    )


def delete_pref(key: str) -> None:
    subprocess.run(
        ["defaults", "delete", str(SAFARI_PLIST), key],
        check=False,
    )


def cmd_status() -> int:
    print("=== 240 Safari UserStyleSheet Status ===")
    print(f"  plist   : {SAFARI_PLIST}")
    print(f"  enabled : {read_pref('UserStyleSheetEnabled')}")
    print(f"  location: {read_pref('UserStyleSheetLocationURLString')}")
    print(f"  target  : {CSS_PATH} (exists={CSS_PATH.is_file()})")
    return 0


def cmd_apply() -> int:
    if not CSS_PATH.is_file():
        print(f"FAIL: missing stylesheet {CSS_PATH}", file=sys.stderr)
        return 1
    if not STATE_FILE.is_file():
        state = {
            "saved_utc": datetime.now(timezone.utc).isoformat(),
            "prev_enabled": read_pref("UserStyleSheetEnabled"),
            "prev_location": read_pref("UserStyleSheetLocationURLString"),
        }
        STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"OK  : saved rollback state to {STATE_FILE}")

    write_pref("UserStyleSheetEnabled", "-bool", "true")
    write_pref("UserStyleSheetLocationURLString", "-string", str(CSS_PATH))
    print(f"OK  : set UserStyleSheetLocationURLString = {CSS_PATH}")
    print("APPLY: PASS (restart Safari if running to reload the stylesheet)")
    return 0


def cmd_rollback() -> int:
    if not STATE_FILE.is_file():
        print(f"FAIL: rollback state not found: {STATE_FILE}", file=sys.stderr)
        return 1
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    prev_en = state.get("prev_enabled")
    prev_loc = state.get("prev_location")
    if prev_en is None:
        delete_pref("UserStyleSheetEnabled")
    else:
        write_pref("UserStyleSheetEnabled", "-bool", "true" if str(prev_en) in ("1", "true", "True") else "false")
    if prev_loc is None:
        delete_pref("UserStyleSheetLocationURLString")
    else:
        write_pref("UserStyleSheetLocationURLString", "-string", prev_loc)
    print(f"OK  : restored UserStyleSheetEnabled={prev_en}, UserStyleSheetLocationURLString={prev_loc}")
    print("ROLLBACK: PASS (restart Safari if running)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply or rollback 240 Safari GPU-saver stylesheet")
    ap.add_argument("action", choices=["status", "apply", "rollback"])
    args = ap.parse_args()
    return {"status": cmd_status, "apply": cmd_apply, "rollback": cmd_rollback}[args.action]()


if __name__ == "__main__":
    sys.exit(main())
