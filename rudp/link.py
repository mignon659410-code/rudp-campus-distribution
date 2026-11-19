"""链路仿真器：不碰真实网卡，在内存里把发送端与接收端连起来。

用途有两个：
1. **单元测试**：给固定的随机种子，丢包/时延可复现，测试结果稳定；
2. **对照实验**：同一份数据在 0% / 2% / 5% / 10% 丢包下的表现可以快速跑几百次，
   不必依赖真机弱网环境。

设计上刻意不引入线程：整个传输过程是单线程事件循环，按"事件时间"推进，
因此跑 1 MB 数据传输通常只需要几十毫秒，适合放进 CI。
"""

from __future__ import annotations

import heapq
import random
from dataclasses import dataclass

from .congestion import CongestionController, FixedWindow
from .receiver import Receiver
from .sender import Sender


@dataclass
class LinkConfig:
    """链路参数。"""

    loss: float = 0.0  # 单向丢包率
    delay: float = 0.01  # 单向传播时延（秒），RTT 约为它的 2 倍
    jitter: float = 0.0  # 时延抖动比例（0.2 表示 ±20%）
    duplicate: float = 0.0  # ACK 重复率（用于制造伪快速重传）
    seed: int = 1
    mss: int = 1024
    window: int = 32
    mode: str = "selective"  # selective | gobackn
    rto_init: float = 0.2
    fixed_window: float | None = None  # 设为数字则用固定窗口，替代 AIMD
    max_time: float = 180.0
    max_events: int = 500_000


class SimulatedLink:
    """单线程事件驱动的链路仿真。"""

    def __init__(self, **kwargs) -> None:
        self.cfg = LinkConfig(**kwargs)

    def transfer(self, data: bytes) -> dict:
        cfg = self.cfg
        rng = random.Random(cfg.seed)
        delivered = bytearray()
        trace: list[tuple[float, float]] = []

        def on_deliver(seq: int, payload: bytes) -> None:
            delivered.extend(payload)

        rx = Receiver(window=cfg.window, on_deliver=on_deliver)
        cc = FixedWindow(cfg.fixed_window) if cfg.fixed_window else CongestionController()
        tx = Sender(
            cc,
            mode=cfg.mode,
            mss=cfg.mss,
            rto_init=cfg.rto_init,
            peer_window=cfg.window,
        )
        tx.enqueue(data)

        events: list[tuple[float, int, str, object]] = []
        counter = 0

        def schedule(when: float, direction: str, pkt) -> None:
            nonlocal counter
            counter += 1
            heapq.heappush(events, (when, counter, direction, pkt))

        def one_way() -> float:
            base = cfg.delay
            if cfg.jitter:
                base *= 1.0 + cfg.jitter * (rng.random() * 2.0 - 1.0)
            return max(1e-6, base)

        now = 0.0
        steps = 0
        while steps < cfg.max_events:
            steps += 1

            for pkt in tx.send_new(now):
                schedule(now + one_way(), "to_rx", pkt)
            for pkt in tx.scan_timeouts(now):
                schedule(now + one_way(), "to_rx", pkt)

            if tx.is_done and not events:
                break
            if not events:
                now += 0.005
                if now > cfg.max_time:
                    break
                continue

            when, _, direction, pkt = heapq.heappop(events)
            now = when
            if now > cfg.max_time:
                break

            if rng.random() < cfg.loss:
                continue

            if direction == "to_rx":
                ack = rx.on_data(pkt)
                schedule(now + one_way(), "to_tx", ack)
                if rng.random() < cfg.duplicate:
                    schedule(now + one_way(), "to_tx", ack)
            else:
                base_before = tx.base
                for retx in tx.on_ack(pkt, now):
                    schedule(now + one_way(), "to_rx", retx)
                if tx.base > base_before and len(trace) < 5000:
                    trace.append((round(now, 6), round(tx.cwnd, 3)))

        return {
            "data": bytes(delivered),
            "complete": len(delivered) == len(data) and tx.is_done,
            "duration": round(now, 6),
            "payload_bytes": len(data),
            "window": cfg.window,
            "mss": cfg.mss,
            "loss": cfg.loss,
            "delay": cfg.delay,
            "mode": cfg.mode,
            "fixed_window": cfg.fixed_window,
            "packets_sent": tx.stats.packets_sent,
            "packets_retransmitted": tx.stats.packets_retransmitted,
            "bytes_sent": tx.stats.bytes_sent,
            "bytes_retransmitted": tx.stats.bytes_retransmitted,
            "retransmit_ratio": round(tx.stats.retransmit_ratio, 4),
            "timeouts": tx.stats.timeouts,
            "fast_retransmits": tx.stats.fast_retransmits,
            "final_cwnd": round(tx.cwnd, 3),
            "events": steps,
            "cwnd_trace": trace,
            "receiver": dict(rx.stats),
        }
