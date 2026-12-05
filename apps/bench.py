"""对照实验：把"为什么非要自己实现可靠传输"跑成数字。

三个实验都写进 `results/benchmark.json` 并渲染成 Markdown 表格，直接粘进报告：

- 实验 A：回退 N（Go-Back-N） vs 选择重传（Selective Repeat），
  在不同丢包率下比较重传字节数与完成时间 —— 结论是 SACK + 只补缺口更省带宽。
- 实验 B：固定窗口 vs AIMD 拥塞控制，在同一丢包率下比较吞吐与重传 ——
  结论是 AIMD 会主动把窗口降到可用带宽附近。
- 实验 C：本机回环上 RUDP vs TCP 的吞吐基准 —— 结论是用户态协议有额外开销，
  但数量级可用，且换来可控性（可注入丢包、可观测每个重传）。

用法::

    python -m apps.bench                    # 全部
    python -m apps.bench --only a,b         # 只跑部分
    python -m apps.bench --payload 1048576
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from pathlib import Path
from statistics import mean

from rudp import RudpConnection, SimulatedLink

from . import fileproto

RESULTS_DIR = Path("results")


# --------------------------------------------------------------------------
# 实验 A / B：链路仿真
# --------------------------------------------------------------------------


def run_link(
    payload: int,
    loss: float,
    mode: str,
    seed: int,
    *,
    fixed_window: float | None = None,
) -> dict:
    link = SimulatedLink(
        loss=loss,
        delay=0.01,
        seed=seed,
        mss=1024,
        window=32,
        mode=mode,
        fixed_window=fixed_window,
        rto_init=0.2,
    )
    return link.transfer(b"X" * payload)


def experiment_a(
    payload: int = 512 * 1024,
    losses: tuple[float, ...] = (0.0, 0.02, 0.05, 0.10),
    seeds: tuple[int, ...] = (1, 2, 3),
) -> list[dict]:
    rows: list[dict] = []
    for loss in losses:
        for mode in ("gobackn", "selective"):
            runs = [run_link(payload, loss, mode, seed) for seed in seeds]
            rows.append(
                {
                    "loss": loss,
                    "mode": mode,
                    "duration": round(mean(r["duration"] for r in runs), 4),
                    "bytes_retransmitted": int(
                        mean(r["bytes_retransmitted"] for r in runs)
                    ),
                    "retransmit_ratio": round(
                        mean(r["retransmit_ratio"] for r in runs), 4
                    ),
                    "timeouts": int(mean(r["timeouts"] for r in runs)),
                    "fast_retransmits": int(
                        mean(r["fast_retransmits"] for r in runs)
                    ),
                    "complete": all(r["complete"] for r in runs),
                }
            )
    return rows


def _downsample(points: list, limit: int = 400) -> list:
    """把 cwnd 采样点等间隔抽稀，便于写进 JSON 后画图。"""
    if len(points) <= limit:
        return points
    step = len(points) / limit
    return [points[int(i * step)] for i in range(limit)]


def experiment_b(
    payload: int = 512 * 1024,
    loss: float = 0.05,
    seeds: tuple[int, ...] = (1, 2, 3),
) -> list[dict]:
    rows: list[dict] = []
    variants = [("fixed(8)", "selective", 8.0), ("aimd", "selective", None)]
    for label, mode, fixed in variants:
        runs = [run_link(payload, loss, mode, seed, fixed_window=fixed) for seed in seeds]
        rows.append(
            {
                "variant": label,
                "loss": loss,
                "duration": round(mean(r["duration"] for r in runs), 4),
                "throughput_bps": round(
                    payload * 8 / max(mean(r["duration"] for r in runs), 1e-9), 1
                ),
                "bytes_retransmitted": int(
                    mean(r["bytes_retransmitted"] for r in runs)
                ),
                "retransmit_ratio": round(mean(r["retransmit_ratio"] for r in runs), 4),
                "final_cwnd": round(mean(r["final_cwnd"] for r in runs), 2),
                "complete": all(r["complete"] for r in runs),
                # 只保留第一个种子的轨迹，够画一条曲线，也避免 JSON 膨胀
                "cwnd_trace": _downsample(runs[0].get("cwnd_trace", [])),
            }
        )
    return rows


# --------------------------------------------------------------------------
# 实验 C：回环 socket 上的 RUDP vs TCP
# --------------------------------------------------------------------------


def _tcp_roundtrip(payload: int) -> float:
    data = b"T" * payload
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]

    def serve() -> None:
        try:
            conn, _ = listener.accept()
            with conn:
                conn.sendall(data)
        finally:
            listener.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    client = socket.create_connection(("127.0.0.1", port))
    started = time.perf_counter()
    got = 0
    try:
        while got < payload:
            block = client.recv(1 << 16)
            if not block:
                break
            got += len(block)
    finally:
        client.close()
        thread.join(timeout=5.0)
    return time.perf_counter() - started


def _rudp_roundtrip(payload: int) -> float:
    data = b"U" * payload
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def serve() -> None:
        try:
            conn = RudpConnection(listener, peer=None, is_client=False)
            if conn.accept(timeout=10.0):
                conn.sendall(data, deadline=60.0)
                conn.close()
        finally:
            listener.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    conn = RudpConnection(client, ("127.0.0.1", port), is_client=True)
    started = time.perf_counter()
    try:
        assert conn.connect(timeout=5.0), "RUDP 握手失败"
        got = 0
        while got < payload:
            block = conn.recv_exact(min(1 << 16, payload - got), deadline=60.0)
            got += len(block)
    finally:
        conn.close()
        client.close()
        thread.join(timeout=5.0)
    return time.perf_counter() - started


def experiment_c(payload: int = 2 * 1024 * 1024) -> dict:
    tcp = min(_tcp_roundtrip(payload) for _ in range(2))
    rudp = min(_rudp_roundtrip(payload) for _ in range(2))
    return {
        "payload": payload,
        "tcp_seconds": round(tcp, 4),
        "rudp_seconds": round(rudp, 4),
        "tcp_mbps": round(payload * 8 / tcp / 1e6, 2),
        "rudp_mbps": round(payload * 8 / rudp / 1e6, 2),
        "rudp_overhead": round(rudp / max(tcp, 1e-9), 2),
    }


# --------------------------------------------------------------------------
# 渲染
# --------------------------------------------------------------------------


def render_markdown(report: dict) -> str:
    lines: list[str] = ["# 基准测试结果", ""]

    lines += [
        "## 实验 A：回退 N vs 选择重传",
        "",
        "| 丢包率 | 模式 | 耗时(s) | 重传字节 | 重传比例 | 超时次数 | 快速重传 | 完整 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for row in report.get("a", []):
        lines.append(
            f"| {row['loss']:.0%} | {row['mode']} | {row['duration']} | "
            f"{row['bytes_retransmitted']} | {row['retransmit_ratio']:.1%} | "
            f"{row['timeouts']} | {row['fast_retransmits']} | "
            f"{'是' if row['complete'] else '否'} |"
        )

    lines += [
        "",
        "## 实验 B：固定窗口 vs AIMD",
        "",
        "| 策略 | 耗时(s) | 吞吐(bps) | 重传字节 | 重传比例 | 最终 cwnd |",
        "|---|---|---|---|---|---|",
    ]
    for row in report.get("b", []):
        lines.append(
            f"| {row['variant']} | {row['duration']} | {row['throughput_bps']:.0f} | "
            f"{row['bytes_retransmitted']} | {row['retransmit_ratio']:.1%} | "
            f"{row['final_cwnd']} |"
        )

    c = report.get("c")
    if c:
        lines += [
            "",
            "## 实验 C：回环 socket 上的 RUDP vs TCP",
            "",
            "| 协议 | 耗时(s) | 吞吐(Mbps) |",
            "|---|---|---|",
            f"| TCP | {c['tcp_seconds']} | {c['tcp_mbps']} |",
            f"| RUDP | {c['rudp_seconds']} | {c['rudp_mbps']} |",
            "",
            f"RUDP/TCP 耗时比：{c['rudp_overhead']}×（{fileproto.human_bytes(c['payload'])} 数据量）",
        ]

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RUDP 对照实验")
    parser.add_argument("--only", default="a,b,c", help="要跑的实验，逗号分隔")
    parser.add_argument("--payload", type=int, default=512 * 1024)
    parser.add_argument("--out", default=str(RESULTS_DIR))
    args = parser.parse_args(argv)

    which = {item.strip().lower() for item in args.only.split(",") if item.strip()}
    out_dir = Path(args.out)
    json_path = out_dir / "benchmark.json"

    # 先读入已有结果，只覆盖本次跑的实验段
    report: dict = {}
    if json_path.exists():
        try:
            report = json.loads(json_path.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            report = {}

    if "a" in which:
        print("[bench] 实验 A：回退N vs 选择重传 …", flush=True)
        report["a"] = experiment_a(args.payload)
    if "b" in which:
        print("[bench] 实验 B：固定窗口 vs AIMD …", flush=True)
        report["b"] = experiment_b(args.payload)
    if "c" in which:
        print("[bench] 实验 C：回环 RUDP vs TCP …", flush=True)
        report["c"] = experiment_c(max(args.payload, 1 << 20))

    out_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), "utf-8"
    )
    markdown = render_markdown(report)
    (out_dir / "benchmark.md").write_text(markdown, "utf-8")
    print()
    print(markdown)
    print(f"[bench] 结果已写入 {out_dir / 'benchmark.json'} 与 {out_dir / 'benchmark.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
