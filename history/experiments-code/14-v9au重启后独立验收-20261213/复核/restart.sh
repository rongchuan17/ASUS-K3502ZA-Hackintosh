set -eu
for r in /Library/Logs/DiagnosticReports/Kernel_2026-12-13-203037*.gpuRestart; do
shasum -a 256 "$r"
grep -E 'Event:|Date/Time:|Application:|OS Version:|Graphics Hardware:|Signature:|Processing hang|Ring is:' "$r" | head -22
done
