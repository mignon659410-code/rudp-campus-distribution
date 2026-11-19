"""RUDP 文件分发客户端：支持断点续传与完整性校验。

用法::

    python -m apps.client --name demo.bin --dest results/download
    python -m apps.client --name demo.bin --dest results/download --no-resume

断点续传的落地方式：
- 数据先写 `<name>.part`，同时写 `<name>.part.json` 记录服务端文件大小；
- 重跑时若 `.part` 存在且记录的 size 与服务端一致，就从 `.part` 的当前长度继续；
- 下载完毕用 SHA-256 校验，通过才重命名为正式文件名，失败则保留 `.part` 供排查。
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from pathlib import Path

from rudp import RudpConnection
from rudp.protocol import DEFAULT_PORT

from . import fileproto

READ_CHUNK = 64 * 1024


class DownloadError(RuntimeError):
    pass


def _read_line(conn: RudpConnection) -> str:
    return conn.recv_line(deadline=120.0).decode("utf-8", "replace")


def download(
    host: str,
    port: int,
    name: str,
    dest_dir: str | Path,
    *,
    resume: bool = True,
    timeout: float = 600.0,
    quiet: bool = False,
) -> dict:
    """下载一个文件，返回统计信息。"""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    final_path = dest / name
    part_path = dest / f"{name}.part"
    meta_path = dest / f"{name}.part.json"

    offset = 0
    if resume and part_path.exists():
        offset = part_path.stat().st_size
        if meta_path.exists():
            try:
                recorded = json.loads(meta_path.read_text("utf-8")).get("size", -1)
            except (OSError, json.JSONDecodeError):
                recorded = -1
            if recorded >= 0 and offset and recorded < offset:
                offset = 0  # 记录的大小比已收数据还小，说明状态坏了，重头来
    if not resume and part_path.exists():
        part_path.unlink(missing_ok=True)
        meta_path.unlink(missing_ok=True)
        offset = 0

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(1.0)
    conn = RudpConnection(sock, (host, port), is_client=True)
    try:
        if not conn.connect(timeout=5.0):
            raise DownloadError("握手失败：服务端未响应（检查 IP/端口/防火墙）")

        if offset > 0:
            conn.sendall(f"RESUME {name} {offset}\n".encode("utf-8"))
        else:
            conn.sendall(f"GET {name}\n".encode("utf-8"))

        reply = _read_line(conn)
        if reply.startswith("ERR"):
            raise DownloadError(reply[4:].strip())
        size, digest = fileproto.parse_meta(reply)

        if offset > size:
            offset = 0
            part_path.unlink(missing_ok=True)

        meta_path.write_text(
            json.dumps({"name": name, "size": size, "sha256": digest}), "utf-8"
        )

        started = time.monotonic()
        got = offset
        mode = "ab" if offset else "wb"
        with open(part_path, mode) as fh:
            while got < size:
                want = min(READ_CHUNK, size - got)
                block = conn.recv_exact(want, deadline=timeout)
                fh.write(block)
                got += len(block)
                if not quiet:
                    pct = got * 100.0 / max(size, 1)
                    print(
                        f"\r  {fileproto.human_bytes(got)} / {fileproto.human_bytes(size)}"
                        f"  {pct:5.1f}%",
                        end="",
                        flush=True,
                    )
        elapsed = max(time.monotonic() - started, 1e-9)

        if not quiet:
            print(flush=True)

        actual = fileproto.sha256_file(part_path)
        if actual != digest:
            raise DownloadError(
                f"SHA-256 不一致：期望 {digest[:12]}… 实际 {actual[:12]}…"
            )

        final_path.unlink(missing_ok=True)
        part_path.replace(final_path)
        meta_path.unlink(missing_ok=True)

        return {
            "name": name,
            "size": size,
            "sha256": digest,
            "resumed_from": offset,
            "duration": round(elapsed, 3),
            "bytes_transferred": size - offset,
            "rate": (size - offset) / elapsed,
            "path": str(final_path),
        }
    finally:
        conn.close()
        sock.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RUDP 文件分发客户端")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--name", required=True, help="服务端共享目录里的文件名")
    parser.add_argument("--dest", default="results/download")
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument("--timeout", type=float, default=600.0)
    args = parser.parse_args(argv)

    try:
        info = download(
            args.host,
            args.port,
            args.name,
            args.dest,
            resume=not args.no_resume,
            timeout=args.timeout,
        )
    except (DownloadError, TimeoutError) as exc:
        print(f"下载失败: {exc}", file=sys.stderr)
        return 1

    print(
        f"完成：{info['name']} {fileproto.human_bytes(info['size'])}，"
        f"用时 {info['duration']}s，"
        f"速率 {fileproto.human_rate(info['rate'])}，"
        f"续传起点 {info['resumed_from']} 字节"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
