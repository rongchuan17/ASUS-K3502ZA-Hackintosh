#!/bin/bash
set -euo pipefail
# K3502ZA OTA Restore v5.1 draft (fixes R2-P0-4 atomic swap + trap rollback + cleanup + checklist)
# Does NOT touch 01-当前已验证基线/ until promoted after reboot + S0ix acceptance.
MODE="${1:---dry-run}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
MANIFEST="$ROOT_DIR/stage/stage_manifest.json"
INSTALLER="$ROOT_DIR/deploy/install_v32_userland.py"

if [[ "$MODE" == "--dry-run" ]]; then
  python3 "$INSTALLER" --dry-run
  python3 "$SCRIPT_DIR/verify_files_v5_1.py" "$MANIFEST" || true
  echo "--- Companion components checklist (verify separately after macOS OTA) ---"
  for p in \
    /usr/local/bin/k3502za-fan-daemon \
    /usr/local/bin/asusfan \
    /usr/local/bin/kbl_helper \
    /Library/LaunchAgents/local.asus.k3502za-refresh-agent.plist \
    /Library/Extensions/HookCase.kext \
    /usr/local/lib/pam/pam_ft9366.so \
    /Library/LaunchDaemons/com.crystalidea.macsfancontrol.smcwrite.plist; do
    if [[ -e "$p" ]]; then echo "  PRESENT: $p"; else echo "  ABSENT : $p"; fi
  done
  exit 0
fi

if [[ "$MODE" == "--apply" ]]; then
  if [[ "$EUID" -ne 0 ]]; then echo "Run with sudo for --apply"; exit 1; fi
  # Atomic group install with automatic rollback on any failure (R2-P0-4)
  python3 "$INSTALLER" --apply
  python3 "$SCRIPT_DIR/verify_files_v5_1.py" "$MANIFEST"
  # Clean stale temp backups only if explicitly requested via CLEAN_OLD_BACKUPS=1
  if [[ "${CLEAN_OLD_BACKUPS:-0}" == "1" ]]; then
    find /Library/GPUBundles/V9AV1 -maxdepth 1 -name '.backup-before-*' -delete
    echo "Cleaned stale /Library/GPUBundles/V9AV1/.backup-before-*"
  fi
  echo "OTA_RESTORE_V5_1_APPLY_OK"
  exit 0
fi

echo "Usage: $0 [--dry-run|--apply]"
exit 2
