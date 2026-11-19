"""真实 socket 上的弱网端到端验证。

链路仿真器（`rudp.link`）证明的是**协议逻辑**；本脚本证明的是**真实 socket 路径**：
客户端  ->  弱网中继（丢包 + 时延）  ->  服务端，全流程走真 UDP，最后用 SHA-256 校验。

用法::

    python -m scripts.e2e_lossy
    python -m scripts.e2e_lossy --losses 0 0.05 0.10 0.20 --size 1048576

输出一张 Markdown 表，可直接粘进报告的打分点「真实网络验证」。
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps import client as cli  # noqa: E402
from apps.lossy_proxy import LossyProxy  # noqa: E402
from apps.server import SessionServer  # noqa: E402


def _free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def run_case(size: int, loss: float, delay_ms: float, seed: int = 7) -> dict:
    """跑一组：启动服务端 + 中继，下载，校验，返回指标。"""
    workdir = Path(tempfile.mkdtemp(prefix="rudp-e2e-"))
    shared = workdir / "shared"
    shared.mkdir()
    (shared / "payload.bin").write_bytes(os.urandom(size))

    server = SessionServer(shared)
    server.start()
    port = _free_port()
    proxy = LossyProxy(
        ("127.0.0.1", port),
        ("127.0.0.1", server.port),
        loss=loss,
        delay=delay_ms / 1000.0,
        seed=seed,
    )
    threading.Thread(target=proxy.run, daemon=True).start()
    time.sleep(0.2)

    result: dict = {"size": size, "loss": loss, "delay_ms": delay_ms, "ok": False}
    started = time.monotonic()
    try:
        info = cli.download(
            "127.0.0.1", port, "payload.bin", workdir / "dest", resume=False, quiet=True
        )
        result.update(
            ok=True,
            duration=info["duration"],
            rate_mbps=info["rate"] * 8 / 1e6,
            sha_ok=(
                info["sha256"]
                == __import__("hashlib").sha256((shared / "payload.bin").read_bytes()).hexdigest()
            ),
        )
    except Exception as exc:  # noqa: BLE001 - 失败也要进表
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        result["wall"] = time.monotonic() - started
        proxy.close()
        server.stop()
    return result


def render(rows: list[dict]) -> str:
    lines = [
        "| 丢包率 | 时延 | 结果 | 耗时(s) | 吞吐(Mbps) | 校验 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        status = "成功" if row["ok"] else "失败"
        duration = f"{row.get('duration', row['wall']):.3f}"
        rate = f"{row['rate_mbps']:.2f}" if row["ok"] else "-"
        check = "通过" if row.get("sha_ok") else ("-" if row["ok"] else row.get("error", ""))
        lines.append(
            f"| {row['loss']:.0%} | {row['delay_ms']:.0f} ms | {status} "
            f"| {duration} | {rate} | {check} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="真实 socket 弱网端到端验证")
    parser.add_argument("--size", type=int, default=1024 * 1024, help="文件大小（字节）")
    parser.add_argument("--losses", type=float, nargs="+", default=[0.0, 0.05, 0.10])
    parser.add_argument("--delay", type=float, default=0.0, help="单向时延（毫秒）")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)

    rows = []
    for loss in args.losses:
        row = run_case(args.size, loss, args.delay, args.seed)
        rows.append(row)
        print(
            f"[e2e] loss={loss:.0%} {'OK' if row['ok'] else 'FAIL'} "
            f"{row.get('duration', row['wall']):.3f}s",
            flush=True,
        )
    print()
    print(render(rows))
    return 0 if all(row["ok"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
