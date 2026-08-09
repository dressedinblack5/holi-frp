#!/bin/sh
# READ-ONLY dump of FRP-hunt phase 2 candidates: metadata (64MB ext4, AOSP FRP
# persistent-store block_dev location) + l_runtimenv1 (2MB runtime NV).
# Ends with `reset` (device leaves download mode, boots normally). NO writes.
cd "$(dirname "$0")"
timeout 500 ./bin/spd_dump --wait 300 exec_addr 0x4ee8 fdl fdl/fdl1-dl.bin 0x5000 fdl fdl/fdl2-dl.bin 0x9efffe00 exec path backup-zte partition_list backup-zte/partitions.xml read_part metadata 0 0xffffffff backup-zte/metadata.bin read_part l_runtimenv1 0 0xffffffff backup-zte/l_runtimenv1.bin print reset 2>&1 | tail -50