"""应用层工具：控制行解析、文件摘要、分块读取。"""

from __future__ import annotations

import hashlib

import pytest

from apps import fileproto
from apps.client import _read_line  # noqa: F401  (确认导出存在)


def test_sha256_file_matches_hashlib(tmp_path):
    path = tmp_path / "f.bin"
    data = b"rudp" * 5000
    path.write_bytes(data)
    assert fileproto.sha256_file(path) == hashlib.sha256(data).hexdigest()


def test_sha256_bytes():
    assert fileproto.sha256_bytes(b"abc") == hashlib.sha256(b"abc").hexdigest()


def test_human_bytes():
    assert fileproto.human_bytes(0) == "0 B"
    assert fileproto.human_bytes(1023) == "1023 B"
    assert fileproto.human_bytes(1024) == "1.0 KB"
    assert fileproto.human_bytes(1536) == "1.5 KB"
    assert fileproto.human_bytes(1024 * 1024) == "1.0 MB"


def test_human_rate():
    assert fileproto.human_rate(1024 * 1024) == "1.0 MB/s"


def test_parse_command():
    assert fileproto.parse_command("GET demo.bin") == ("GET", ["demo.bin"])
    assert fileproto.parse_command("  resume  a.bin   1024 \n") == (
        "RESUME",
        ["a.bin", "1024"],
    )
    assert fileproto.parse_command("list") == ("LIST", [])
    with pytest.raises(ValueError):
        fileproto.parse_command("   ")


def test_meta_roundtrip():
    raw = fileproto.build_meta(1234, "deadbeef")
    assert raw == b"OK 1234 deadbeef\n"
    assert fileproto.parse_meta(raw.decode()) == (1234, "deadbeef")


def test_parse_meta_rejects_garbage():
    with pytest.raises(ValueError):
        fileproto.parse_meta("NO 1 2")


def test_error_line_has_no_newlines():
    raw = fileproto.build_error("bad\nthing\rhere")
    assert raw == b"ERR bad thing here\n"
    assert raw.count(b"\n") == 1


def test_iter_file_chunks_with_offset(tmp_path):
    path = tmp_path / "chunks.bin"
    path.write_bytes(bytes(range(256)) * 4)
    chunks = list(fileproto.iter_file_chunks(path, offset=100, chunk_size=32))
    assert b"".join(chunks) == path.read_bytes()[100:]
    assert all(len(c) <= 32 for c in chunks)


def test_iter_file_chunks_offset_beyond_eof(tmp_path):
    path = tmp_path / "short.bin"
    path.write_bytes(b"abc")
    assert list(fileproto.iter_file_chunks(path, offset=10)) == []
