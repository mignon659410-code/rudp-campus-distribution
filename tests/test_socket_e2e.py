"""真实 socket 上的端到端测试：下载、断点续传、错误处理。

这些测试不依赖外网：服务端 bind 到 127.0.0.1:0，由系统分配端口。
"""

from __future__ import annotations

import json
import os
import socket
from pathlib import Path

import pytest

from apps import client as cli
from apps.client import DownloadError, download
from apps.server import resolve_shared
from rudp import RudpConnection


def test_download_roundtrip(server, shared_dir: Path, tmp_path: Path):
    payload = os.urandom(120 * 1024)
    (shared_dir / "demo.bin").write_bytes(payload)

    info = download("127.0.0.1", server.port, "demo.bin", tmp_path / "dl", quiet=True)

    assert info["size"] == len(payload)
    assert info["resumed_from"] == 0
    assert Path(info["path"]).read_bytes() == payload
    assert not (tmp_path / "dl" / "demo.bin.part").exists()


def test_resume_from_existing_part(server, shared_dir: Path, tmp_path: Path):
    payload = os.urandom(200 * 1024)
    (shared_dir / "big.bin").write_bytes(payload)

    dest = tmp_path / "dl"
    dest.mkdir()
    cut = 64 * 1024
    (dest / "big.bin.part").write_bytes(payload[:cut])
    (dest / "big.bin.part.json").write_text(
        json.dumps({"name": "big.bin", "size": len(payload), "sha256": "x"}), "utf-8"
    )

    info = download("127.0.0.1", server.port, "big.bin", dest, quiet=True)

    assert info["resumed_from"] == cut
    assert info["bytes_transferred"] == len(payload) - cut
    assert Path(info["path"]).read_bytes() == payload


def test_no_resume_starts_over(server, shared_dir: Path, tmp_path: Path):
    payload = os.urandom(50 * 1024)
    (shared_dir / "again.bin").write_bytes(payload)

    dest = tmp_path / "dl"
    dest.mkdir()
    (dest / "again.bin.part").write_bytes(b"garbage")

    info = download(
        "127.0.0.1", server.port, "again.bin", dest, resume=False, quiet=True
    )
    assert info["resumed_from"] == 0
    assert Path(info["path"]).read_bytes() == payload


def test_missing_file_reports_error(server, tmp_path: Path):
    with pytest.raises(DownloadError):
        download("127.0.0.1", server.port, "nope.bin", tmp_path / "dl", quiet=True)


def test_list_command(server, shared_dir: Path):
    (shared_dir / "a.txt").write_bytes(b"aaa")
    (shared_dir / "b.txt").write_bytes(b"bbb")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    conn = RudpConnection(sock, ("127.0.0.1", server.port), is_client=True)
    try:
        assert conn.connect(timeout=5.0)
        conn.sendall(b"LIST\n")
        lines = []
        while True:
            line = conn.recv_line(deadline=10.0).decode("utf-8")
            if line == "END":
                break
            lines.append(line)
    finally:
        conn.close()
        sock.close()

    names = sorted(line.split()[0] for line in lines)
    assert names == ["a.txt", "b.txt"]


def test_resolve_shared_blocks_traversal(tmp_path: Path):
    shared = tmp_path / "shared"
    shared.mkdir()
    (shared / "ok.bin").write_bytes(b"x")
    (tmp_path / "secret.bin").write_bytes(b"x")

    assert resolve_shared(shared, "ok.bin").name == "ok.bin"
    with pytest.raises(ValueError):
        resolve_shared(shared, "../secret.bin")
    with pytest.raises(FileNotFoundError):
        resolve_shared(shared, "missing.bin")
