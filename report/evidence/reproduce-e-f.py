from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import select
import struct
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from apps.client import download
from apps.server import SessionServer
from rudp.packet import Packet, TYPE_DATA, decode_sack
from rudp.sender import Sender
from rudp.connection import RudpConnection

OUT = Path(sys.argv[2]) / "report" / "evidence"
SCRATCH = Path(os.environ["TEMP"])
DUMPCAP = Path(os.environ["ProgramFiles"]) / "Wireshark" / "dumpcap.exe"
FLAGS = subprocess.CREATE_NO_WINDOW


def loopback():
    completed = subprocess.run([DUMPCAP, "-D"], capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=FLAGS, timeout=10)
    for line in completed.stdout.splitlines():
        if "NPF_Loopback" in line:
            return line.split()[1]
    return None


@contextmanager
def capture(name, device, port, *, packet_count=None, seconds=10):
    if not device:
        yield None
        return
    out = OUT / name
    args = [DUMPCAP, "-i", device, "-f", f"udp port {port}", "-q", "-w", out,
            "-a", f"duration:{seconds}"]
    if packet_count:
        args += ["-a", f"packets:{packet_count}"]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=FLAGS)
    try:
        time.sleep(0.8)
        if proc.poll() is not None:
            raise RuntimeError(proc.communicate()[1].decode("utf-8", "replace"))
        yield out
    finally:
        try:
            _, stderr = proc.communicate(timeout=seconds+5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise RuntimeError("Capture did not stop within its limit")
        if proc.returncode:
            raise RuntimeError(stderr.decode("utf-8", "replace"))
        if not out.is_file() or out.stat().st_size < 120:
            raise RuntimeError(f"No packets in {out.name}")
        print(f"抓包：{out.name}，过滤 udp port {port}，{out.stat().st_size} 字节")


def spawn(module, args, logfile):
    with logfile.open("wb") as handle:
        return subprocess.Popen(
            [sys.executable, "-u", "-m", module, *map(str, args)],
            stdout=handle, stderr=subprocess.STDOUT,
            creationflags=FLAGS, cwd=ROOT,
        )


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_start(proc, logfile, marker):
    for _ in range(250):
        if marker in logfile.read_text("utf-8", errors="replace"):
            return
        if proc.poll() is not None:
            raise RuntimeError(logfile.read_text("utf-8", errors="replace"))
        time.sleep(0.02)
    raise RuntimeError(f"Server did not start: {logfile.name}")


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def run_resume():
    work = Path(tempfile.mkdtemp(prefix="rudp-resume-", dir=SCRATCH))
    shared, dest = work / "shared", work / "download"
    shared.mkdir()
    dest.mkdir()
    name = "big.bin"
    source = shared / name
    expected = 100 * (1 << 20)
    with source.open("wb") as handle:
        for _ in range(100):
            handle.write(os.urandom(1 << 20))
    source_hash = sha256(source)
    part = dest / (name + ".part")
    meta = dest / (name + ".part.json")
    final = dest / name
    port = int(os.environ.get("RUDP_RESUME_PORT", free_port()))
    server_cmd = ["--host", "127.0.0.1", "--port", port, "--shared", shared]
    client_cmd = ["--host", "127.0.0.1", "--port", port, "--name", name, "--dest", dest]
    service_log = work / "server-initial.log"
    client_log = work / "client-initial.log"
    server = spawn("apps.server", server_cmd, service_log)
    try:
        wait_start(server, service_log, "分发服务端已启动")
        client = spawn("apps.client", client_cmd, client_log)
        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if part.exists() and part.stat().st_size >= 8 * (1 << 20):
                    stop(client)
                    break
                if client.poll() is not None:
                    raise RuntimeError(client_log.read_text("utf-8", errors="replace")[-2000:])
                time.sleep(0.01)
            else:
                raise RuntimeError("No partial file within deadline")
        finally:
            stop(client)
    finally:
        stop(server)
    offset = part.stat().st_size
    assert 0 < offset < expected and meta.exists() and not final.exists()
    before = [{"file": p.name, "bytes": p.stat().st_size} for p in sorted(dest.iterdir())]
    print(f"停止首次下载：.part = {offset} 字节，元数据仍存在，原文件 = {expected} 字节", flush=True)
    service2 = work / "server-resumed.log"
    client2 = work / "client-resumed.log"
    server = spawn("apps.server", server_cmd, service2)
    try:
        wait_start(server, service2, "分发服务端已启动")
        device = loopback()
        with capture("F-resume.pcapng", device, port, packet_count=70, seconds=8):
            client = spawn("apps.client", client_cmd, client2)
            try:
                if client.wait(180):
                    raise RuntimeError(client2.read_text("utf-8", errors="replace")[-3000:])
            finally:
                stop(client)
    finally:
        stop(server)
    service_lines = service2.read_text("utf-8", errors="replace").splitlines()
    client_lines = client2.read_text("utf-8", errors="replace").splitlines()
    resumed_line = next(line for line in service_lines if f"RESUME {name} {offset}" in line)
    sent = expected - offset
    sent_line = next(line for line in service_lines if f"发送 {name}: {sent} 字节" in line)
    client_complete = next(line for line in client_lines if f"续传起点 {offset} 字节" in line)
    final_hash = sha256(final)
    assert source_hash == final_hash and final.stat().st_size == expected
    assert not part.exists() and not meta.exists()
    result = {
        "server_port": port, "source_bytes": expected, "resumed_from": offset,
        "bytes_after_resume": sent, "sha256_source": source_hash, "sha256_download": final_hash,
        "before_resume": before, "after_resume": [{"file": final.name, "bytes": final.stat().st_size}],
        "server_resume_line": resumed_line, "server_sent_line": sent_line,
        "client_complete_line": client_complete,
        "capture": "F-resume.pcapng" if device else None,
    }
    (OUT / "F-resume.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", "utf-8")
    log = [
        "实验 F | 本机回环 UDP，100 MiB 文件",
        f"服务端固定在本次实验端口 {port}，客户端两次执行同一下载命令。",
        "第一次下载达到 8 MiB 后，终止客户端进程，中断传输。",
        *[f"中断后：{entry['file']}  {entry['bytes']} 字节" for entry in before],
        "重启串行服务端，保留客户端部分文件。再次运行同一下载命令。",
        resumed_line, sent_line, client_complete,
        f"完成后：{final.name}  {expected} 字节；.part 和 .part.json 已清理。",
        f"源文件 SHA-256：{source_hash}",
        f"下载件 SHA-256：{final_hash}",
        "校验：通过。续传请求偏移等于 .part 大小，服务端实际发送量等于剩余字节数。",
    ]
    (OUT/"F-resume.log").write_text("\n".join(log)+"\n", "utf-8")
    print("\n".join(log))


class SelectiveLossRelay(threading.Thread):
    """在两段真实回环 UDP socket 之间转发，仅丢弃指定 DATA 的第一次发送。"""

    def __init__(self, server_port, target, events):
        super().__init__(daemon=True)
        self.target = target
        self.events = events
        self.front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.front.bind(("127.0.0.1", 0))
        self.back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.back.connect(("127.0.0.1", server_port))
        self.port = self.front.getsockname()[1]
        self.done = threading.Event()
        self.dropped = False

    def run(self):
        sender = None
        while not self.done.is_set():
            readable, _, _ = select.select([self.front, self.back], [], [], 0.1)
            for sock in readable:
                try:
                    data, origin = sock.recvfrom(65535)
                    if sock is self.front:
                        sender = origin
                        self.back.send(data)
                    elif sender:
                        pkt = Packet.decode(data)
                        if pkt.type == TYPE_DATA and pkt.seq == self.target and not self.dropped:
                            self.events.append({"event": "drop_original", "seq": pkt.seq})
                            self.dropped = True
                        else:
                            self.front.sendto(data, sender)
                except ConnectionResetError:
                    continue

    def close(self):
        self.done.set()
        self.join(2)
        self.front.close()
        self.back.close()



def write_pdu_capture(path, records):
    def tlv(tag, data):
        data += b"\x00" * (-len(data) % 4)
        return struct.pack("!HH", tag, len(data)) + data

    with path.open("wb") as handle:
        handle.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 252))
        for when, source, dest, raw in records:
            meta = tlv(12, b"course_rudp") + tlv(20, socket.inet_aton(source[0])) + tlv(21, socket.inet_aton(dest[0]))
            meta += b"".join(tlv(tag, struct.pack("!I", value)) for tag, value in [(24, 3), (25, source[1]), (26, dest[1])])
            packet = meta + tlv(0, b"") + raw
            seconds, micros = divmod(when, 1000000)
            handle.write(struct.pack("<IIII", seconds, micros, len(packet), len(packet)) + packet)


@contextmanager
def observe_socket(port, pcap):
    rows = []
    original_send, original_feed = RudpConnection._send_packet, RudpConnection.feed

    def observed_send(connection, packet):
        result = original_send(connection, packet)
        endpoint = connection.sock.getsockname()
        if endpoint[1] == port and connection.peer:
            rows.append((time.time_ns()//1000, endpoint, connection.peer, packet.encode()))
        return result

    def observed_feed(connection, raw, addr=None):
        endpoint = connection.sock.getsockname()
        if endpoint[1] == port and addr is not None:
            rows.append((time.time_ns()//1000, addr, endpoint, raw))
        return original_feed(connection, raw, addr)

    RudpConnection._send_packet, RudpConnection.feed = observed_send, observed_feed
    try:
        yield
    finally:
        RudpConnection._send_packet, RudpConnection.feed = original_send, original_feed
        if rows:
            write_pdu_capture(OUT / pcap, rows)


def fixed_local_server(shared, port):
    server = SessionServer(shared)
    server.sock.close()
    server.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.sock.bind(("127.0.0.1", port))
    server.sock.settimeout(0.2)
    server.port = port
    return server


def run_packet_evidence():
    device = loopback()
    work = Path(tempfile.mkdtemp(prefix="rudp-capture-", dir=SCRATCH))
    shared = work / "shared"
    shared.mkdir()
    source = shared / "payload.bin"
    source.write_bytes(os.urandom(128 * 1024))
    expected_hash = sha256(source)
    results = []
    original_ack, original_timeout = Sender.on_ack, Sender.scan_timeouts
    for port, case, target in [(9000, "handshake", None), (9001, "fast-retransmit", 12), (9002, "timeout", 0)]:
        events = []

        def on_ack(sender, ack, now):
            retransmissions = original_ack(sender, ack, now)
            for packet in retransmissions:
                events.append({"event": "fast_retransmit", "seq": packet.seq,
                               "ack": ack.ack, "sack": decode_sack(ack.payload)})
            return retransmissions

        def on_timeout(sender, now):
            before = sender.rto
            retransmissions = original_timeout(sender, now)
            for packet in retransmissions:
                events.append({"event": "timeout_retransmit", "seq": packet.seq, "rto_s": before})
            return retransmissions

        Sender.on_ack, Sender.scan_timeouts = on_ack, on_timeout
        server = fixed_local_server(shared, port)
        server.start()
        relay = SelectiveLossRelay(server.port, target, events) if target is not None else None
        if relay:
            relay.start()
        try:
            pcap = f"E-{case}.pcapng" if device else f"E-{case}-socket.pcap"
            evidence_context = capture(pcap, device, server.port, seconds=7) if device else observe_socket(server.port, pcap)
            with evidence_context:
                info = download("127.0.0.1", relay.port if relay else server.port,
                                source.name, work / case, quiet=True, timeout=6)
            assert info["sha256"] == expected_hash
            if target is not None:
                expected = "fast_retransmit" if case == "fast-retransmit" else "timeout_retransmit"
                assert relay.dropped and any(event["event"] == expected and event["seq"] == target for event in events), (case, events)
            row = {"case": case, "server_port": server.port, "relay_port": relay.port if relay else None,
                   "pcap": pcap, "source": "Npcap" if device else "server UDP socket", "size": info["size"], "sha256": info["sha256"], "events": events}
            results.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
        finally:
            if relay:
                relay.close()
            server.stop()
            Sender.on_ack, Sender.scan_timeouts = original_ack, original_timeout
    (OUT / "E-events.json").write_text(json.dumps(results, ensure_ascii=False, indent=2)+"\n", "utf-8")


if sys.argv[1] == "resume":
    run_resume()
elif sys.argv[1] == "packets":
    run_packet_evidence()
else:
    raise SystemExit("expected resume or packets")

