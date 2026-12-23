#!/bin/bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
exec sudo python3 "$DIR/deploy_v32_efi.py" --rollback
