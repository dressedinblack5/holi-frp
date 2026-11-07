#!/usr/bin/env python3
"""
Samsung LOKE/Odin Protocol over USB Bulk Endpoints (pyusb)
Based on: https://github.com/samsung-loki/samsung-docs
Bypasses CDC ACM serial layer — uses bulk endpoints directly
"""

import usb.core
import usb.util
import struct
import sys
import argparse
from dataclasses import dataclass
from typing import List, Optional
from enum import IntEnum

class PacketType(IntEnum):
    PIT = 0x65
    FLASH = 0x66

class FlashCmd(IntEnum):
    REQUEST = 0x00
    BEGIN_SEQ = 0x02
    END_SEQ_PHONE = 0x07
    END_SEQ_MODEM = 0x03

class PitCmd(IntEnum):
    REQUEST_DUMP = 0x01
    DUMP_BLOCK = 0x02
    END_DUMP = 0x03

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

class OdinProtocolUSB:
    VENDOR_ID = 0x04e8
    PRODUCT_ID = 0x685d
    
    def __init__(self, debug: bool = False):
        self.debug = debug
        self.dev = None
        self.ep_out = None
        self.ep_in = None
        self.pit_entries: List = []
    
    def _log(self, msg: str):
        if self.debug:
            print(f"[DEBUG] {msg}")
    
    def connect(self) -> bool:
        """Find and configure device"""
        self.dev = usb.core.find(idVendor=self.VENDOR_ID, idProduct=self.PRODUCT_ID)
        if self.dev is None:
            print("ERROR: Device not found")
            return False
        
        self._log(f"Found device: {self.dev}")
        
        # Detach kernel driver if attached
        for cfg in self.dev:
            for intf in cfg:
                if intf.bInterfaceNumber == 1:  # CDC Data interface
                    if self.dev.is_kernel_driver_active(intf.bInterfaceNumber):
                        try:
                            self.dev.detach_kernel_driver(intf.bInterfaceNumber)
                            self._log(f"Detached kernel driver from interface {intf.bInterfaceNumber}")
                        except usb.core.USBError as e:
                            self._log(f"Could not detach kernel driver: {e}")
        
        # Missing claim_interface/alt-setting here makes bulk reads time out (heimdall does both).
        try:
            usb.util.claim_interface(self.dev, 1)
            self._log("Claimed interface 1")
        except usb.core.USBError as e:
            self._log(f"claim_interface failed: {e}")
            return False

        try:
            self.dev.set_interface_altsetting(interface=1, alternate_setting=0)
            self._log("Set alt setting 0 on interface 1")
        except usb.core.USBError as e:
            self._log(f"set_interface_altsetting failed: {e}")
        
        # Find bulk endpoints on interface 1
        cfg = self.dev.get_active_configuration()
        intf = usb.util.find_descriptor(cfg, bInterfaceNumber=1, bAlternateSetting=0)
        
        if intf is None:
            print("ERROR: Could not find interface 1 (CDC Data)")
            return False
        
        self.ep_out = usb.util.find_descriptor(
            intf,
            custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_OUT
        )
        self.ep_in = usb.util.find_descriptor(
            intf,
            custom_match=lambda e: usb.util.endpoint_direction(e.bEndpointAddress) == usb.util.ENDPOINT_IN
        )
        
        if self.ep_out is None or self.ep_in is None:
            print("ERROR: Could not find bulk endpoints")
            return False
        
        self._log(f"Endpoints: OUT={self.ep_out.bEndpointAddress:02X}, IN={self.ep_in.bEndpointAddress:02X}")
        return True
    
    def _send_raw(self, data: bytes, timeout: int = 5000):
        self._log(f"TX ({len(data)}): {data.hex()[:100]}...")
        self.ep_out.write(data, timeout=timeout)

    def _send_zlp(self):
        """Zero-length bulk write — heimdall's SendPacket default kEmptyTransferAfter."""
        try:
            self.ep_out.write(b"", timeout=100)
        except usb.core.USBError:
            pass

    def _drain(self):
        """heimdall's empty-transfer read: 1-byte read into a dummy buffer, failure ignored."""
        try:
            self.ep_in.read(1, timeout=100)
        except usb.core.USBError:
            pass

    def _send_packet(self, ptype: int, *fields: int):
        """1024-byte control packet + ZLP (mirrors heimdall BridgeManager::SendPacket)."""
        pkt = struct.pack("<I", int(ptype))
        for f in fields:
            pkt += struct.pack("<I", int(f))
        self._send_raw(pkt.ljust(1024, b"\x00"))
        self._send_zlp()

    def _read_exact(self, n: int) -> bytes:
        data = b""
        timeouts = 0
        while len(data) < n:
            try:
                chunk = self.ep_in.read(min(n - len(data), 512), timeout=5000)
                data += bytes(chunk)
                timeouts = 0
            except usb.core.USBError as e:
                if e.errno == 110 and timeouts < 2:
                    timeouts += 1
                    continue
                raise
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
    
    def _try_handshake(self, magic: bytes) -> bool:
        self._send_raw(magic)
        try:
            resp = self._read_exact(4)
        except usb.core.USBError as e:
            self._log(f"{magic.decode()} read failed: {e}")
            return False
        self._log(f"{magic.decode()} -> {resp}")
        return resp == b"LOKE"

    def handshake(self) -> bool:
        """ODIN -> LOKE handshake over bulk endpoint"""
        self._log("Sending ODIN handshake...")
        return self._try_handshake(b"ODIN") or self._try_handshake(b"THOR")
    
    def dvif(self) -> str:
        """Get device info"""
        self._send_raw(b"DVIF")
        data = b""
        while True:
            try:
                chunk = bytes(self.ep_in.read(256, timeout=1500))
            except usb.core.USBError as e:
                self._log(f"DVIF read stopped: {e}")
                break
            if not chunk:
                break
            data += chunk
            if data.count(b"@#") >= 2 and data.rstrip().endswith(b"@#"):
                break
        info = data.decode('ascii', errors='ignore')
        self._log(f"DVIF: {info}")
        return info

    def loke_init(self, total_size: int = 0) -> bool:
        """Initialize LOKE session"""
        self._log(f"LOKE_Initialize(size={total_size})")
        self._pkt(0x66, 0x00)
        self._pkt(0x66, 0x02, total_size)
        self._pkt(0x66, 0x07, 0, 0, 0, 0, 0, 1)
        return True
    
    def read_pit(self) -> bytes:
        """Dump full PIT — mirrors heimdall BridgeManager::ReceivePitFile exactly."""
        self._log("Requesting PIT dump...")
        self._send_packet(PacketType.PIT, PitCmd.REQUEST_DUMP)
        resp = self._read_exact(8)                       # PitFileResponse
        if struct.unpack("<I", resp[0:4])[0] != PacketType.PIT:
            raise RuntimeError(f"unexpected PIT size response: {resp.hex()}")
        pit_size = struct.unpack("<I", resp[4:8])[0]
        self._log(f"PIT size: {pit_size} bytes")

        pit_data = b""
        while len(pit_data) < pit_size:
            block = len(pit_data) // 500
            want = min(500, pit_size - len(pit_data))    # final block may be short
            self._send_packet(PacketType.PIT, PitCmd.DUMP_BLOCK, block)
            pit_data += self._read_exact(want)
            if len(pit_data) >= pit_size:
                self._drain()                            # kEmptyTransferAfter on last part

        self._send_packet(PacketType.PIT, PitCmd.END_DUMP)
        end = self._read_exact(8)
        if struct.unpack("<I", end[0:4])[0] != PacketType.PIT:
            raise RuntimeError(f"unexpected PIT end response: {end.hex()}")
        self._log(f"PIT dump complete: {len(pit_data)} bytes")
        return pit_data
    
    def parse_pit(self, data: bytes):
        """Parse a Samsung PIT. Layout from heimdall libpit: 28-byte header, 132-byte entries.

        Entry fields (all u32 LE): binaryType, deviceType, identifier, attributes,
        updateAttributes, blockSizeOrOffset, blockCount, fileOffset, fileSize,
        then partitionName[32], flashFilename[32], fotaFilename[32].
        """
        if len(data) < 28:
            raise ValueError("PIT too small")

        magic, count = struct.unpack("<II", data[0:8])
        if magic != 0x12349876:
            raise ValueError(f"bad PIT magic: 0x{magic:08X}")
        self._log(f"PIT header: magic=0x{magic:08X}, count={count}")

        entries = []
        for i in range(count):
            off = 28 + i * 132
            if off + 132 > len(data):
                self._log(f"  entry {i} truncated, stopping")
                break

            bt, dt, pid, attrs, upd, start, bcount, _fo, _fs = struct.unpack("<9I", data[off:off + 36])
            name = data[off + 36:off + 68].decode('ascii', errors='ignore').rstrip('\x00')
            filename = data[off + 68:off + 100].decode('ascii', errors='ignore').rstrip('\x00')
            fota = data[off + 100:off + 132].decode('ascii', errors='ignore').rstrip('\x00')

            entries.append({
                'binary_type': bt,
                'device_type': dt,
                'partition_id': pid,
                'attributes': attrs,
                'update_attributes': upd,
                'start_addr': start,
                'size': bcount,
                'name': name,
                'filename': filename,
                'delta': fota,
            })

            if self.debug:
                self._log(f"  [{i}] {name}: id={pid}, bt={bt}, dt={dt}, start={start}, blocks={bcount}, file={filename}")

        self.pit_entries = entries
        return entries
    
    def find_partition(self, name: str):
        for e in self.pit_entries:
            if e['name'].lower() == name.lower():
                return e
        return None
    
    def list_partitions(self):
        print(f"\n{'Name':<20} {'ID':<6} {'Type':<5} {'Dev':<5} {'Start':<12} {'Size':<10} {'Filename'}")
        print("-" * 90)
        for e in self.pit_entries:
            print(f"{e['name']:<20} {e['partition_id']:<6} {e['binary_type']:<5} {e['device_type']:<5} 0x{e['start_addr']:<10X} {e['size']:<10} {e['filename']}")
    
    def flash_partition(self, entry: dict, data: bytes) -> bool:
        """Flash a single partition by PIT entry"""
        self._log(f"Flashing partition: {entry['name']} ({len(data)} bytes)")
        
        self._pkt(0x66, 0x00)
        self._pkt(0x66, 0x02, len(data))
        
        chunk_size = 131072
        for i in range(0, len(data), chunk_size):
            chunk = data[i:i+chunk_size]
            self._send_raw(chunk)
            resp = self._read_exact(8)
            part_idx = struct.unpack("<I", resp[4:8])[0]
            if self.debug and part_idx % 10 == 0:
                self._log(f"  Chunk {part_idx} OK")
        
        self._pkt(0x66, 0x07,
            0,
            len(data),
            entry['binary_type'],
            entry['device_type'],
            entry['partition_id'],
            1)
        
        self._log(f"✓ Flashed {entry['name']} successfully")
        return True
    
    def close(self):
        if self.dev:
            usb.util.dispose_resources(self.dev)


def main():
    parser = argparse.ArgumentParser(description="Samsung LOKE/Odin Protocol over USB Bulk")
    parser.add_argument("--list", action="store_true", help="List all partitions from PIT")
    parser.add_argument("-p", "--partition", help="Partition name to flash")
    parser.add_argument("-f", "--file", help="Binary file to flash")
    parser.add_argument("--debug", action="store_true", help="Enable debug output")
    parser.add_argument("--read-pit", help="Dump PIT to file")
    parser.add_argument("--dvif", action="store_true", help="Send DVIF device-info request before PIT dump")
    parser.add_argument("--no-handshake", action="store_true",
                        help="Skip ODIN->LOKE handshake (device keeps session open for the whole boot)")
    
    args = parser.parse_args()
    
    if args.partition and not args.file:
        parser.error("--partition requires --file")
    if args.file and not args.partition:
        parser.error("--file requires --partition")
    
    print("Samsung LOKE/Odin Protocol over USB Bulk")
    print("Connecting to 04e8:685d...")
    
    try:
        odin = OdinProtocolUSB(debug=args.debug)
        
        if not odin.connect():
            return 1
        
        # Handshake. The device answers ODIN->LOKE only ONCE per boot; afterwards the
        # session stays open and further handshakes time out. So a failed handshake is
        # not fatal — continue and let the PIT request decide.
        if args.no_handshake:
            print("Skipping handshake (--no-handshake)")
        elif not odin.handshake():
            print("Handshake failed — assuming session already open, continuing...")
        
        if args.dvif:
            info = odin.dvif()
            if info:
                print(f"Device: {info.strip()}")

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
                    print(f"  {e['name']}")
                return 1
            
            print(f"\nTarget: {entry['name']}")
            print(f"  ID: {entry['partition_id']}, Type: {entry['binary_type']}, Dev: {entry['device_type']}")
            print(f"  Size in PIT: {entry['size']} blocks ({entry['size'] * 512} bytes)")
            
            with open(args.file, "rb") as f:
                file_data = f.read()
            
            print(f"  File size: {len(file_data)} bytes")
            
            if len(file_data) != entry['size'] * 512:
                print(f"WARNING: File size ({len(file_data)}) != PIT size ({entry['size'] * 512})")
                resp = input("Continue anyway? (y/N): ")
                if resp.lower() != 'y':
                    return 1
            
            confirm = input(f"FLASH {entry['name']}? This CANNOT be undone! (yes/NO): ")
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