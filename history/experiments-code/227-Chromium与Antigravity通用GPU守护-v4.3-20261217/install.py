#!/usr/bin/env python3
"""
Install, check status, or roll back local.asus.k3502za-antigravity-gpu-guard (v4.3).
Unlocks GPU rasterization (removes --disable-gpu-rasterization) based on v25 A/B evidence
while preserving --disable-skia-graphite, --disable-zero-copy,
--disable-gpu-memory-buffer-compositor-resources, --force-prefers-reduced-motion,
all three v4.2 GPU memory caps, exclude.txt, and v4.2/v4.1/v3 rollback paths.
"""
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ARCHIVE_ROOT = os.path.dirname(HERE)
BIN_LOCAL = os.path.join(HERE, "bin", "antigravity-gpu-guard")
V42_INSTALL = os.path.join(
    ARCHIVE_ROOT, "07-增量诊断", "20261203-1408-Chromium与Antigravity通用GPU守护-v4.2", "install.py"
)
V41_INSTALL = os.path.join(
    ARCHIVE_ROOT, "07-增量诊断", "20261130-2312-Chromium与Antigravity通用GPU守护-v4", "install.py"
)
V3_INSTALL = os.path.join(
    ARCHIVE_ROOT, "07-增量诊断", "20261130-1030-Antigravity防IOSurface风暴与WindowServer过载守护-v3", "install.py"
)

HOME = os.path.expanduser("~")
SUPPORT_DIR = os.path.join(HOME, "Library", "Application Support", "K3502ZA-AntigravityGPUGuard")
BIN_INSTALLED = os.path.join(SUPPORT_DIR, "antigravity-gpu-guard")
BIN_BACKUP_V42 = os.path.join(SUPPORT_DIR, ".backup-v4.2-antigravity-gpu-guard")
LOG_FILE = os.path.join(HOME, "Library", "Logs", "k3502za-antigravity-gpu-guard.log")

LABEL = "local.asus.k3502za-antigravity-gpu-guard"
PLIST_PATH = os.path.join(HOME, "Library", "LaunchAgents", f"{LABEL}.plist")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_plist() -> bytes:
    obj = {
        "Label": LABEL,
        "ProgramArguments": [BIN_INSTALLED],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ProcessType": "Interactive",
        "LimitLoadToSessionType": "Aqua",
        "StandardOutPath": LOG_FILE,
        "StandardErrorPath": LOG_FILE,
    }
    return plistlib.dumps(obj, fmt=plistlib.FMT_XML)


def uid_domain() -> str:
    return f"gui/{os.getuid()}"


def cmd_install() -> int:
    if not os.path.exists(BIN_LOCAL):
        print(f"ERROR: compiled binary not found at {BIN_LOCAL}", file=sys.stderr)
        return 1

    os.makedirs(SUPPORT_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(PLIST_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)

    # Preserve existing v4.2 binary before upgrading (never overwrite existing backup)
    if os.path.exists(BIN_INSTALLED) and not os.path.exists(BIN_BACKUP_V42):
        shutil.copy2(BIN_INSTALLED, BIN_BACKUP_V42)
        print(f"Backed up v4.2   : {BIN_BACKUP_V42} (sha256={sha256_file(BIN_BACKUP_V42)})")

    tmp_bin = BIN_INSTALLED + ".tmp-v4.3"
    shutil.copy2(BIN_LOCAL, tmp_bin)
    os.chmod(tmp_bin, 0o755)
    os.replace(tmp_bin, BIN_INSTALLED)

    with open(PLIST_PATH, "wb") as f:
        f.write(make_plist())
    os.chmod(PLIST_PATH, 0o644)

    subprocess.run(["/bin/launchctl", "bootout", f"{uid_domain()}/{LABEL}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run(["/bin/launchctl", "bootstrap", uid_domain(), PLIST_PATH],
                       capture_output=True, text=True)
    if r.returncode != 0:
        r2 = subprocess.run(["/bin/launchctl", "load", "-w", PLIST_PATH],
                            capture_output=True, text=True)
        if r2.returncode != 0:
            print(f"ERROR: launchctl bootstrap failed: {r.stderr.strip()} / {r2.stderr.strip()}", file=sys.stderr)
            return 1

    print(f"Installed binary : {BIN_INSTALLED} (sha256={sha256_file(BIN_INSTALLED)})")
    print(f"Installed plist  : {PLIST_PATH} (sha256={sha256_file(PLIST_PATH)})")
    print(f"Log file         : {LOG_FILE}")
    return cmd_status()


def cmd_status() -> int:
    r = subprocess.run(["/bin/launchctl", "print", f"{uid_domain()}/{LABEL}"],
                       capture_output=True, text=True)
    print(f"launchctl status ({LABEL}): exit={r.returncode}")
    for line in r.stdout.splitlines():
        if any(k in line for k in ["state =", "pid =", "last exit code =", "path ="]):
            print(" ", line.strip())
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r", errors="replace") as f:
            tail = f.read().splitlines()[-15:]
        print("Recent log lines:")
        for l in tail:
            print(" ", l)
    return 0 if r.returncode == 0 else 1


def cmd_rollback(target_script: str, name: str) -> int:
    if not os.path.exists(target_script):
        print(f"ERROR: {name} installer not found at {target_script}", file=sys.stderr)
        return 1
    return subprocess.run([sys.executable, target_script, "install"]).returncode


def cmd_uninstall() -> int:
    subprocess.run(["/bin/launchctl", "bootout", f"{uid_domain()}/{LABEL}"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(PLIST_PATH):
        os.remove(PLIST_PATH)
        print(f"Removed {PLIST_PATH}")
    if os.path.exists(SUPPORT_DIR):
        shutil.rmtree(SUPPORT_DIR)
        print(f"Removed {SUPPORT_DIR}")
    print("Uninstall complete.")
    return 0


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    if action == "install":
        return cmd_install()
    if action == "status":
        return cmd_status()
    if action in ("rollback", "rollback-v4.2"):
        return cmd_rollback(V42_INSTALL, "v4.2")
    if action == "rollback-v4.1":
        return cmd_rollback(V41_INSTALL, "v4.1")
    if action == "rollback-v3":
        return cmd_rollback(V3_INSTALL, "v3")
    if action == "uninstall":
        return cmd_uninstall()
    print("Usage: install.py [install|status|rollback-v4.2|rollback-v4.1|rollback-v3|uninstall]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
