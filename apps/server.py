"""RUDP 文件分发服务端。

用法::

    python -m apps.server --shared shared --port 9000

设计取舍：**串行处理单个客户端**。
UDP 没有连接，一个 socket 会同时收到多个客户端的报文；如果边收边发而不做按
地址解复用，就很容易把 A 的数据发到 B，或者把 B 的 ACK 当成 A 的。正确的做法是
一个读线程把报文按 peer 入队、每个 peer 一个状态机，这属于本项目"进阶里程碑"，
初版选择串行以保证**正确性可验证**（文档里明确写出这一限制）。
"""

from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
from pathlib import Path

from rudp import RudpConnection
from rudp.protocol import DEFAULT_PORT

from . import fileproto


def resolve_shared(shared: Path, name: str) -> Path:
    """把客户端给的文件名限定在 shared 目录内，防止 ../ 越权。"""
    root = shared.resolve()
    target = (root / name).resolve()
    if target != root and not target.is_relative_to(root):
        raise ValueError("非法路径")
    if not target.is_file():
        raise FileNotFoundError("文件不存在")
    return target


def handle_client(conn: RudpConnection, shared: Path) -> None:
    peer = conn.peer
    try:
        line = conn.recv_line(deadline=60.0).decode("utf-8", "replace")
    except (TimeoutError, ValueError) as exc:
        print(f"[{peer}] 读取命令失败: {exc}", flush=True)
        return

    try:
        cmd, args = fileproto.parse_command(line)
    except ValueError as exc:
        conn.sendall(fileproto.build_error(str(exc)))
        return

    print(f"[{peer}] {cmd} {' '.join(args)}", flush=True)

    if cmd == "LIST":
        entries = sorted(p for p in shared.iterdir() if p.is_file())
        for path in entries:
            digest = fileproto.sha256_file(path)
            conn.sendall(
                f"{path.name} {path.stat().st_size} {digest}\n".encode("utf-8")
            )
        conn.sendall(b"END\n")
        return

    if cmd in ("GET", "RESUME"):
        if not args:
            conn.sendall(fileproto.build_error("缺少文件名"))
            return
        try:
            path = resolve_shared(shared, args[0])
        except (ValueError, FileNotFoundError) as exc:
            conn.sendall(fileproto.build_error(str(exc)))
            return

        offset = 0
        if cmd == "RESUME":
            try:
                offset = int(args[1]) if len(args) > 1 else 0
            except ValueError:
                conn.sendall(fileproto.build_error("offset 必须是整数"))
                return
            if offset < 0:
                offset = 0

        size = path.stat().st_size
        digest = fileproto.sha256_file(path)
        conn.sendall(fileproto.build_meta(size, digest))

        sent = offset
        started = time.monotonic()
        for block in fileproto.iter_file_chunks(path, offset=offset):
            conn.sendall(block)
            sent += len(block)
        elapsed = max(time.monotonic() - started, 1e-9)
        print(
            f"[{peer}] 发送 {path.name}: {sent - offset} 字节"
            f"（共 {size}），{fileproto.human_rate((sent - offset) / elapsed)}",
            flush=True,
        )
        return

    if cmd == "QUIT":
        return

    conn.sendall(fileproto.build_error(f"未知命令 {cmd}"))


class SessionServer(threading.Thread):
    """后台线程版串行服务端：一次服务一个会话，供测试与验证脚本复用。

    与 `serve()` 行为一致，区别是绑定随机端口并能被 `stop()` 停下，
    因此可以在同一个进程里跑多组对照实验。
    """

    def __init__(
        self,
        shared: Path,
        host: str = "127.0.0.1",
        *,
        rto_min: float = 0.05,
        window: int = 64,
        mode: str = "selective",
        idle_timeout: float = 5.0,
    ) -> None:
        super().__init__(daemon=True)
        self.shared = Path(shared)
        self.shared.mkdir(parents=True, exist_ok=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, 0))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._stop_event = threading.Event()
        self.errors: list[str] = []
        self.rto_min = rto_min
        self.window = window
        self.mode = mode
        self.idle_timeout = idle_timeout

    def run(self) -> None:  # pragma: no cover - 线程体
        while not self._stop_event.is_set():
            conn = RudpConnection(
                self.sock,
                peer=None,
                is_client=False,
                rto_min=self.rto_min,
                window=self.window,
                mode=self.mode,
                idle_timeout=self.idle_timeout,
            )
            try:
                if not conn.accept(timeout=0.5):
                    continue
                handle_client(conn, self.shared)
            except OSError as exc:  # 套接字关闭时的正常退出
                if self._stop_event.is_set():
                    return
                self.errors.append(f"{type(exc).__name__}: {exc}")
            except (TimeoutError, ValueError) as exc:  # 会话级失败不影响后续连接
                self.errors.append(str(exc))
            finally:
                conn.close()

    def stop(self) -> None:
        self._stop_event.set()
        self.join(timeout=2.0)
        try:
            self.sock.close()
        except OSError:
            pass


def serve(shared: Path, host: str = "0.0.0.0", port: int = DEFAULT_PORT) -> None:
    shared.mkdir(parents=True, exist_ok=True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    print(
        f"RUDP 分发服务端已启动：{host}:{port}，共享目录 {shared.resolve()}",
        flush=True,
    )

    try:
        while True:
            conn = RudpConnection(
                sock, peer=None, is_client=False, idle_timeout=5.0
            )
            if not conn.accept(timeout=1.0):
                continue
            try:
                handle_client(conn, shared)
            except (TimeoutError, ConnectionError, OSError) as exc:
                print(f"[{conn.peer}] 会话异常: {exc}", flush=True)
            finally:
                conn.close()
    except KeyboardInterrupt:
        print("\n服务端退出。", flush=True)
    finally:
        sock.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RUDP 文件分发服务端")
    parser.add_argument("--shared", default="shared", help="共享目录")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    serve(Path(args.shared), args.host, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
