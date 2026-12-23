set -e
for i in 1 2 3 4 5 6 7 8; do
 /usr/bin/python3 -B check.py "ambient$i"
 sleep 3
done
