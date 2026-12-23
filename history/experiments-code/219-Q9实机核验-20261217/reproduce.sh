set -eu
/usr/bin/python3 -B verify.py
/usr/bin/python3 -B streams.py natural | diff - streams.txt
/usr/bin/python3 -B link.py natural | diff - link.txt
/usr/bin/python3 -B associate.py natural | diff - associate.txt
/usr/bin/python3 -B bcs.py natural/events.bin
/usr/bin/python3 -B stages.py natural/events.bin
for d in 207 209; do
 /usr/bin/python3 -B order.py ../$d-*/a | diff - order$d.txt
done
