"""Record only RUDP UDP over localhost for this lab's four fixed server ports."""
import os
from pathlib import Path
import socket
import struct
import sys
import time

work = Path(__file__).resolve().parent
ports = set(range(9000, 9004))
try:
    sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_UDP)
    sock.bind(("127.0.0.1", 0))
    try:
        sock.ioctl(socket.SIO_RCVALL, socket.RCVALL_ON)
    except OSError:
        pass
    sock.settimeout(0.25)
    with (work / "ipv4-loopback.pcap").open("wb") as stream:
        stream.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 101))
        stream.flush()
        deadline = time.monotonic() + 210
        (work / "capture-ready.txt").write_text("Windows IPv4 raw socket active", "ascii")
        while time.monotonic() < deadline and not (work / "capture-stop.txt").exists():
            try:
                packet, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue
            if len(packet) < 28 or packet[0] >> 4 != 4 or packet[9] != 17:
                continue
            if packet[12:20] != b"\x7f\x00\x00\x01"*2:
                continue
            offset = (packet[0] & 15)*4
            if len(packet) < offset+10 or packet[offset+8:offset+10] != b"RU":
                continue
            src, dst = struct.unpack_from("!HH", packet, offset)
            if src not in ports and dst not in ports:
                continue
            seconds, micros = divmod(time.time_ns() // 1000, 1000000)
            stream.write(struct.pack("<IIII", seconds, micros, len(packet), len(packet)) + packet)
            stream.flush()
    sock.close()
except Exception as exc:
    (work / "capture-error.txt").write_text(f"{type(exc).__name__}: {exc}", "utf-8")
    raise

