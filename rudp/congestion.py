"""拥塞控制：慢启动 + 拥塞避免 + 超时回退 + 快速恢复（AIMD）。

对照 TCP（RFC 5681）：
- cwnd < ssthresh：慢启动，每个 ACK 让 cwnd + acked（每 RTT 翻倍）
- cwnd >= ssthresh：拥塞避免，每个 ACK 让 cwnd + acked/cwnd（每 RTT 加 1）
- 超时：ssthresh = cwnd/2（下限 2），cwnd 回到 1，重新慢启动
- 三次重复 ACK：ssthresh = cwnd/2，cwnd = ssthresh + 3（快速恢复窗口膨胀），
  每多一个重复 ACK 再 +1；收到新 ACK 时退出恢复，cwnd 回落到 ssthresh

"快速恢复窗口膨胀"这一步不是可选项：不做它，cwnd 会立刻掉到 ssthresh 以下，
在途报文被抽干，接收端再也发不出足够的重复 ACK，一次丢包就退化成等超时。
实测中省略它会让真实 socket 弱网传输慢一个数量级。

注意：本实现按"包"计量 cwnd，而不是按字节。实验报告里要说明这个简化，
以及它对高 RTT 链路的影响。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CongestionController:
    """AIMD 拥塞控制器（单位：包）。"""

    cwnd: float = 1.0
    ssthresh: float = 32.0
    min_cwnd: float = 1.0
    max_cwnd: float = 256.0
    in_recovery: bool = False

    def on_ack(self, acked: int = 1) -> None:
        """确认了 acked 个新包（累积确认前移）。"""
        if acked <= 0:
            return
        if self.in_recovery:
            # 快速恢复结束：窗口收敛到 ssthresh
            self.in_recovery = False
            self.cwnd = max(self.ssthresh, self.min_cwnd)
            return
        if self.cwnd < self.ssthresh:
            self.cwnd += acked
        else:
            self.cwnd += acked / self.cwnd
        self.cwnd = min(self.cwnd, self.max_cwnd)

    def on_dup_ack(self) -> None:
        """重复 ACK：快速恢复期间窗口膨胀，让管道不被抽干。"""
        if self.in_recovery:
            self.cwnd = min(self.cwnd + 1.0, self.max_cwnd)

    def on_timeout(self) -> None:
        """超时重传：网络拥塞的信号，窗口砍半后退回慢启动。"""
        self.in_recovery = False
        self.ssthresh = max(self.cwnd / 2.0, 2.0)
        self.cwnd = self.min_cwnd

    def on_fast_retransmit(self) -> None:
        """三次重复 ACK：轻度拥塞，窗口砍半并进入快速恢复。"""
        self.ssthresh = max(self.cwnd / 2.0, 2.0)
        self.cwnd = min(self.ssthresh + 3.0, self.max_cwnd)
        self.in_recovery = True

    @property
    def state(self) -> str:
        if self.in_recovery:
            return "fast-recovery"
        return "slow-start" if self.cwnd < self.ssthresh else "congestion-avoidance"


class FixedWindow:
    """固定窗口（不做拥塞控制），用于做 A/B 对照实验。"""

    def __init__(self, cwnd: float = 8.0) -> None:
        self.cwnd = float(cwnd)
        self.in_recovery = False

    def on_ack(self, acked: int = 1) -> None:
        return None

    def on_dup_ack(self) -> None:
        return None

    def on_timeout(self) -> None:
        return None

    def on_fast_retransmit(self) -> None:
        return None

    @property
    def state(self) -> str:
        return "fixed"
