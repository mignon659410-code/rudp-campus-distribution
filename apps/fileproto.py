"""应用层分发协议：控制行格式与文件工具。

控制协议刻意做成"文本行 + 二进制体"的混合形式：
- 控制行便于用 `nc` / 抓包肉眼调试；
- 文件内容紧跟其后走 RUDP 数据段，避免 base64 带来的 33% 膨胀。

命令（客户端 → 服务端，均以 \\n 结尾）::

    LIST
    GET <文件名>
    RESUME <文件名> <已收字节数>
    QUIT

应答（服务端 → 客户端）::

    OK <总字节数> <sha256>\\n        ← 随后紧跟文件内容
    ERR <原因>\\n
    END\\n                            ← LIST 结束标记
    <文件名> <字节数> <sha256>\\n      ← LIST 的每一条
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterator

PROTOCOL_NAME = "rudp-file/1"


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> str:
    """计算整个文件的 SHA-256。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk_size)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def human_bytes(n: float) -> str:
    units = ["B", "KB", "MB", "GB", "TB"]
    idx = 0
    while n >= 1024 and idx < len(units) - 1:
        n /= 1024.0
        idx += 1
    return f"{n:.1f} {units[idx]}" if idx else f"{int(n)} {units[idx]}"


def human_rate(bytes_per_sec: float) -> str:
    return f"{human_bytes(bytes_per_sec)}/s"


def parse_command(line: str) -> tuple[str, list[str]]:
    """把一行控制命令拆成 (命令, 参数列表)。"""
    parts = line.strip().split()
    if not parts:
        raise ValueError("空命令")
    return parts[0].upper(), parts[1:]


def build_meta(size: int, digest: str) -> bytes:
    return f"OK {size} {digest}\n".encode("utf-8")


def parse_meta(line: str) -> tuple[int, str]:
    parts = line.strip().split()
    if len(parts) != 3 or parts[0].upper() != "OK":
        raise ValueError(f"非法的 OK 应答: {line!r}")
    return int(parts[1]), parts[2]


def build_error(message: str) -> bytes:
    # 控制行里不允许出现换行，避免把一行拆成两行
    clean = message.replace("\r", " ").replace("\n", " ")
    return f"ERR {clean}\n".encode("utf-8")


def iter_file_chunks(
    path: str | Path,
    offset: int = 0,
    chunk_size: int = 64 * 1024,
) -> Iterator[bytes]:
    """按块读取文件；offset 用于断点续传。"""
    with open(path, "rb") as fh:
        if offset:
            fh.seek(offset)
        while True:
            block = fh.read(chunk_size)
            if not block:
                return
            yield block
