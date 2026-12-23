#!/bin/bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
exec sudo python3 "$DIR/install_v32_userland.py" --rollback
