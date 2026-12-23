#!/bin/sh
set -eu
# One sample per new directory. Only scalar counters, no GPU service.
date '+%F %T %z' > time.txt
/usr/sbin/sysctl kern.bootsessionuuid debug.xepm.async_ccs debug.xepm.single_el debug.xepm.high_pri_credits debug.xepm.async_defers debug.xepm.async_ccs_defers debug.xepm.async_hw_waits debug.xepm.single_el_blocks debug.xepm.bcs_idlw debug.xepm.ccs_idlw debug.xepm.rcs_single_el_blocks debug.xepm.rcs_el1_seen debug.xepm.csb_sem_fix_n > counters.txt
../../工具/last
date '+%F %T %z' >> time.txt
cat time.txt counters.txt
