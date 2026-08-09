#!/bin/sh
cd "$(dirname "$0")"
timeout 400 ./bin/spd_dump --wait 300 exec_addr 0x4ee8 fdl fdl/fdl1-dl.bin 0x5000 fdl fdl/fdl2-dl.bin 0x9efffe00 exec path backup-zte partition_list backup-zte/partitions.xml read_part ztepersist 0 0xffffffff backup-zte/ztepersist.bin read_part ztecfg 0 0xffffffff backup-zte/ztecfg.bin read_part miscdata 0 0xffffffff backup-zte/miscdata.bin print reset 2>&1 | tail -50
