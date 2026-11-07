#!/usr/bin/env python3
"""
Samsung LOKE/Odin Protocol Implementation for Download Mode
Based on: https://github.com/samsung-loki/samsung-docs
Writes protect partitions directly via proprietary protocol
"""

import serial
import struct
import sys
import argparse
from dataclasses import dataclass
from typing import List, Optional, BinaryIO
from enum import IntEnum

class PacketType(IntEnum):
    PIT = 0x65
    FLASH = 0x66

class FlashCmd(IntEnum):
    REQUEST = 0x00
    BEGIN_SEQ = 0x02
    END_SEQ_PHONE = 0x07   # AP/Phone
    END_SEQ_MODEM = 0x03   # CP/Modem

class PitCmd(IntEnum):
    REQUEST_DUMP = 0x01
    DUMP_BLOCK = 0x02
    END_DUMP = 0x03

# PIT structures
PIT_MAGIC = 0x544950  # "PIT" in little endian + padding

@dataclass
class PitEntryV1:
    binary_type: int
    device_type: int
    partition_id: int
    start_addr: int
    size: int
    name: str
    filename: str
    delta: str

@dataclass
class PitEntryV2:
    binary_type: int
    device_type: int
    partition_id: int
    start_addr: int
    size: int
    name: str
    filename: str
    delta: str

@dataclass
class PitEntry:
    binary_type: int
    device_type: int
    partition_id: int
    start_addr: int
    size: int
    name: str
    filename: str
    delta: str

class OdinProtocol:
    def __init__(self, port: str, baud: int = 115200, timeout: float = 30.0, debug: bool = False):
        self.ser = serial.Serial(port, baud, timeout=timeout)
        self.debug = debug
        self.pit_entries: List[PitEntry] = []
    
    def _log(self, msg: str):
        if self.debug:
            print(f"[DEBUG] {msg}")
    
    def _send_raw(self, data: bytes):
        self._log(f"TX: {data.hex()[:100]}...")
        self.ser.write(data)
    
    def _read_exact(self, n: int) -> bytes:
        data = self.ser.read(n)
        self._log(f"RX ({len(data)}): {data.hex()[:100]}...")
        return data
    
    def _pkt(self, ptype: int, cmd: int, *args) -> bytes:
        """Send 1024-byte packet with 8-byte header"""
        pkt = struct.pack("<II", ptype, cmd)
        for a in args:
            pkt += struct.pack("<I", a)
        pkt = pkt.ljust(1024, b'\x00')
        self._send_raw(pkt)
        return self._read_exact(8)
    
    def handshake(self) -> bool:
        """ODIN -> LOKE handshake"""
        self._log("Sending ODIN handshake...")
        self._send_raw(b"ODIN")
        resp = self._read_exact(4)
        if resp == b"LOKE":
            self._log("Handshake OK: ODIN/LOKE")
            return True
        elif resp == b"OKAY":
            # Try THOR
            self._log("Trying THOR handshake...")
            self._send_raw(b"THOR")
            resp = self._read_exact(4)
            if resp == b"LOKE":
                self._log("Handshake OK: THOR/LOKE")
                return True
        self._log(f"Handshake failed: {resp}")
        return False
    
    def dvif(self) -> str:
        """Get device info"""
        self._send_raw(b"DVIF")
        resp = self.ser.read(2048).decode('ascii', errors='ignore')
        self._log(f"DVIF: {resp}")
        return resp
    
    def loke_init(self, total_size: int = 0) -> bool:
        """Initialize LOKE session"""
        self._log(f"LOKE_Initialize(size={total_size})")
        self._pkt(PacketType.FLASH, FlashCmd.REQUEST)
        self._pkt(PacketType.FLASH, FlashCmd.BEGIN_SEQ, total_size)
        self._pkt(PacketType.FLASH, FlashCmd.END_SEQ_PHONE,
            0,          # Phone/AP
            0,          # seq length
            0, 0, 0,    # binary_type, device_type, partition_id
            1)          # is_last
        return True
    
    def read_pit(self) -> bytes:
        """Dump full PIT from device"""
        self._log("Requesting PIT dump...")
        self._send_raw(struct.pack("<II", PacketType.PIT, PitCmd.REQUEST_DUMP))
        resp = self._read_exact(8)
        pit_size = struct.unpack("<I", resp[4:8])[0]
        self._log(f"PIT size: {pit_size} bytes")
        
        pit_data = b""
        block = 0
        while len(pit_data) < pit_size:
            self._send_raw(struct.pack("<IIBB", 
                PacketType.PIT, PitCmd.DUMP_BLOCK, block & 0xFF, (block >> 8) & 0xFF) + b"\x00\x00")
            chunk = self._read_exact(508)
            pit_data += chunk
            block += 1
        
        self._send_raw(struct.pack("<II", PacketType.PIT, PitCmd.END_DUMP))
        self._log(f"PIT dump complete: {len(pit_data)} bytes")
        return pit_data
    
    def parse_pit(self, data: bytes) -> List[PitEntry]:
        """Parse PIT v1 or v2 format"""
        entries = []
        offset = 0
        
        # Check header
        if len(data) < 20:
            raise ValueError("PIT too small")
        
        magic = struct.unpack("<I", data[0:4])[0]
        count = struct.unpack("<I", data[4:8])[0]
        gang_name = data[8:16].decode('ascii', errors='ignore').rstrip('\x00')
        project_name = data[16:24].decode('ascii', errors='ignore').rstrip('\x00')
        
        self._log(f"PIT header: magic=0x{magic:08X}, count={count}, gang={gang_name}, project={project_name}")
        
        offset = 24
        entry_size_v1 = 84
        entry_size_v2 = 104
        
        # Try v2 first (larger)
        is_v2 = False
        if count * entry_size_v2 <= len(data) - 24:
            is_v2 = True
        
        entry_size = entry_size_v2 if is_v2 else entry_size_v1
        self._log(f"Using PIT v{'2' if is_v2 else '1'}, entry_size={entry_size}")
        
        for i in range(count):
            if offset + entry_size > len(data):
                break
            
            entry_data = data[offset:offset + entry_size]
            
            if is_v2:
                # v2 format
                bt, dt, pid = struct.unpack("<III", entry_data[0:12])
                start_addr, size = struct.unpack("<QQ", entry_data[12:28])
                name = entry_data[28:60].decode('ascii', errors='ignore').rstrip('\x00')
                filename = entry_data[60:92].decode('ascii', errors='ignore').rstrip('\x00')
                delta = entry_data[92:124].decode('ascii', errors='ignore').rstrip('\x00')
            else:
                # v1 format
                bt, dt, pid = struct.unpack("<III", entry_data[0:12])
                start_addr, size = struct.unpack("<QQ", entry_data[12:28])
                name = entry_data[28:60].decode('ascii', errors='ignore').rstrip('\x00')
                filename = entry_data[60:92].decode('ascii', errors='ignore').rstrip('\x00')
                delta = entry_data[92:124].decode('ascii', errors='ignore').rstrip('\x00')
            
            entry = PitEntry(
                binary_type=bt,
                device_type=dt,
                partition_id=pid,
                start_addr=start_addr,
                size=size,
                name=name,
                filename=filename,
                delta=delta
            )
            entries.append(entry)
            
            if self.debug:
                self._log(f"  [{i}] {name}: id={pid}, bt={bt}, dt={dt}, start=0x{start_addr:X}, size={size}, file={filename}")
            
            offset += entry_size
        
        self.pit_entries = entries
        return entries
    
    def find_partition(self, name: str) -> Optional[PitEntry]:
        for e in self.pit_entries:
            if e.name.lower() == name.lower():
                return e
        return None
    
    def list_partitions(self):
        print(f"\n{'Name':<20} {'ID':<6} {'Type':<5} {'Dev':<5} {'Start':<12} {'Size':<10} {'Filename'}")
        print("-" * 90)
        for e in self.pit_entries:
            print(f"{e.name:<20} {e.partition_id:<6} {e.binary_type:<5} {e.device_type:<5} 0x{e.start_addr:<10X} {e.size:<10} {e.filename}")
    
    def flash_partition(self, entry: PitEntry, data: bytes) -> bool:
        """Flash a single partition by PIT entry"""
        self._log(f"Flashing partition: {entry.name} ({len(data)} bytes)")
        
        # Request flash
        self._pkt(PacketType.FLASH, FlashCmd.REQUEST)
        
        # Begin sequence
        self._pkt(PacketType.FLASH, FlashCmd.BEGIN_SEQ, len(data))
        
        # Send chunks (128KB = 131072 bytes)
        chunk_size = 131072
        for i in range(0, len(data), chunk_size):
            chunk = data[i:i+chunk_size]
            self._send_raw(chunk)
            resp = self._read_exact(8)
            part_idx = struct.unpack("<I", resp[4:8])[0]
            if self.debug and part_idx % 10 == 0:
                self._log(f"  Chunk {part_idx} OK")
        
        # End sequence - PHONE/AP
        self._pkt(PacketType.FLASH, FlashCmd.END_SEQ_PHONE,
            0,                      # Phone/AP
            len(data),              # sequence byte length
            entry.binary_type,      # binary type from PIT
            entry.device_type,      # device type from PIT (8=UFS)
            entry.partition_id,     # partition identifier from PIT
            1)                      # is_last_sequence
        
        self._log(f"✓ Flashed {entry.name} successfully")
        return True
    
    def close(self):
        self.ser.close()


def main():
    parser = argparse.ArgumentParser(description="Samsung LOKE/Odin Protocol - Write protect partitions")
    parser.add_argument("port", help="USB device path (e.g. /dev/bus/usb/005/011)")
    parser.add_argument("-l", "--list", action="store_true", help="List all partitions from PIT")
    parser.add_argument("-p", "--partition", help="Partition name to flash (e.g. protect1)")
    parser.add_argument("-f", "--file", help="Binary file to flash")
    parser.add_argument("--debug", action="store_true", help="Enable debug output")
    parser.add_argument("--read-pit", help="Dump PIT to file")
    
    args = parser.parse_args()
    
    if args.partition and not args.file:
        parser.error("--partition requires --file")
    if args.file and not args.partition:
        parser.error("--file requires --partition")
    
    print(f"Samsung LOKE/Odin Protocol Tool")
    print(f"Connecting to {args.port}...")
    
    try:
        odin = OdinProtocol(args.port, debug=args.debug)
        
        # Handshake
        if not odin.handshake():
            print("ERROR: Handshake failed")
            return 1
        
        # Device info
        info = odin.dvif()
        print(f"Device: {info.strip()}")
        
        # Initialize
        odin.loke_init(0)
        
        # Read PIT
        pit_data = odin.read_pit()
        odin.parse_pit(pit_data)
        
        # Save PIT if requested
        if args.read_pit:
            with open(args.read_pit, "wb") as f:
                f.write(pit_data)
            print(f"PIT saved to {args.read_pit}")
        
        # List partitions
        if args.list or args.debug:
            odin.list_partitions()
        
        # Flash partition
        if args.partition and args.file:
            entry = odin.find_partition(args.partition)
            if not entry:
                print(f"ERROR: Partition '{args.partition}' not found in PIT")
                print("Available partitions:")
                for e in odin.pit_entries:
                    print(f"  {e.name}")
                return 1
            
            print(f"\nTarget: {entry.name}")
            print(f"  ID: {entry.partition_id}, Type: {entry.binary_type}, Dev: {entry.device_type}")
            print(f"  Size in PIT: {entry.size} blocks ({entry.size * 512} bytes)")
            
            with open(args.file, "rb") as f:
                file_data = f.read()
            
            print(f"  File size: {len(file_data)} bytes")
            
            if len(file_data) != entry.size * 512:
                print(f"WARNING: File size ({len(file_data)}) != PIT size ({entry.size * 512})")
                resp = input("Continue anyway? (y/N): ")
                if resp.lower() != 'y':
                    return 1
            
            confirm = input(f"FLASH {entry.name}? This CANNOT be undone! (yes/NO): ")
            if confirm.lower() != 'yes':
                print("Aborted")
                return 1
            
            odin.flash_partition(entry, file_data)
            print("SUCCESS!")
        
        odin.close()
        return 0
        
    except Exception as e:
        print(f"ERROR: {e}")
        if args.debug:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())