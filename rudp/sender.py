"""发送端：滑动窗口 + RTO 自适应 + 快速重传 + 选择性重传（SACK）。

状态机概览：

    应用层 enqueue()  ──► pending 队列
                             │
                        send_new() 受 min(cwnd, 对端窗口) 约束
                             ▼
                      outstanding（已发未确认）
                             │
        ┌────────────────────┼─────────────────────┐
   累积 ACK 前移        超时扫描 scan_timeouts   三次重复 ACK
     base 前移          （cwnd 砍半 → 1）        （cwnd 砍半）
     释放窗口               │                       │
                       按 mode 重传            重传 base

mode="selective"：只重传未被 SACK 覆盖的段（现代实现，省带宽）
mode="gobackn"  ：重传全部未确认段（回退 N，教科书对照）
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Optional

from .congestion import CongestionController, FixedWindow
from .packet import Packet, TYPE_DATA, decode_sack


@dataclass
class Segment:
    """一个已发送待确认的数据段。"""

    seq: int
    payload: bytes
    last_sent_at: float
    first_sent_at: float
    send_count: int = 1

    @property
    def retransmitted(self) -> bool:
        return self.send_count > 1


@dataclass
class SenderStats:
    total_bytes: int = 0
    packets_sent: int = 0
    bytes_sent: int = 0
    packets_retransmitted: int = 0
    bytes_retransmitted: int = 0
    timeouts: int = 0
    fast_retransmits: int = 0

    @property
    def retransmit_ratio(self) -> float:
        """重传字节占发送字节的比例。"""
        if self.bytes_sent <= 0:
            return 0.0
        return self.bytes_retransmitted / self.bytes_sent


class Sender:
    """可靠发送端，不直接持有 socket —— 便于单元测试和链路仿真。"""

    def __init__(
        self,
        congestion: Optional[object] = None,
        *,
        mode: str = "selective",
        mss: int = 1200,
        rto_init: float = 0.30,
        rto_min: float = 0.05,
        rto_max: float = 8.0,
        peer_window: int = 64,
    ) -> None:
        if mode not in ("selective", "gobackn"):
            raise ValueError(f"不支持的重传模式：{mode}")
        self.cc = congestion if congestion is not None else CongestionController()
        self.mode = mode
        self.mss = mss
        self.rto = rto_init
        self.rto_min = rto_min
        self.rto_max = rto_max
        self.peer_window = max(1, peer_window)

        self.base = 0  # 最老的未确认序号
        self.next_seq = 0  # 下一个要分配的新序号
        self.pending: deque[bytes] = deque()
        self.outstanding: dict[int, Segment] = {}
        self.sack_blocks: list[tuple[int, int]] = []
        self.dup_acks = 0
        # 已经为哪个 base 做过快速重传：同一个丢失段只快速重传一次，
        # 否则后续重复 ACK 会反复触发，每触发一次 cwnd 就减半（实测能把
        # cwnd 从 64 打到 3，吞吐掉到 20 KB/s）。
        self._fast_retx_base: Optional[int] = None
        self.srtt: Optional[float] = None
        self.rttvar: Optional[float] = None
        self._last_ack_at = 0.0
        self._backed_off = False
        self.stats = SenderStats()

    # ---------- 应用层接口 ----------

    def enqueue(self, data: bytes) -> None:
        """把数据切成 MSS 大小的段放进待发队列。"""
        self.stats.total_bytes += len(data)
        for offset in range(0, len(data), self.mss):
            self.pending.append(data[offset : offset + self.mss])

    # ---------- 状态查询 ----------

    @property
    def cwnd(self) -> float:
        return self.cc.cwnd

    @property
    def in_flight(self) -> int:
        return len(self.outstanding)

    @property
    def pending_bytes(self) -> int:
        return sum(len(p) for p in self.pending)

    @property
    def is_done(self) -> bool:
        """所有数据都已确认。"""
        return not self.pending and not self.outstanding

    # ---------- 发送 ----------

    def send_new(self, now: float) -> list[Packet]:
        """在窗口允许的范围内发送新数据。"""
        limit = min(int(self.cc.cwnd), self.peer_window) - len(self.outstanding)
        packets: list[Packet] = []
        while self.pending and limit > 0:
            payload = self.pending.popleft()
            seq = self.next_seq
            self.next_seq += 1
            self.outstanding[seq] = Segment(
                seq=seq, payload=payload, last_sent_at=now, first_sent_at=now
            )
            packets.append(Packet(type=TYPE_DATA, seq=seq, payload=payload))
            self.stats.packets_sent += 1
            self.stats.bytes_sent += len(payload)
            limit -= 1
        return packets

    # ---------- 确认处理 ----------

    def on_ack(self, pkt: Packet, now: float) -> list[Packet]:
        """处理一个 ACK，返回需要立即重传的报文。"""
        self.peer_window = max(1, pkt.window)
        self.sack_blocks = decode_sack(pkt.payload)

        if pkt.ack > self.base:
            return self._on_new_ack(pkt, now)

        if self.outstanding:
            self.dup_acks += 1
            inflate = getattr(self.cc, "on_dup_ack", None)
            if inflate is not None:
                inflate()  # 快速恢复期间膨胀窗口，避免管道被抽干
            if self.dup_acks >= 3 and self._fast_retx_base != self.base:
                # 同一次丢失事件只快速重传一次：实测中放宽这条（每次重复 ACK
                # 都补发一个缺口）会让 10% 丢包下的耗时从 88s 涨到 123s，
                # 因为多发的副本本身就在挤占带宽。
                return self._fast_retransmit(now)
        return []

    def _on_new_ack(self, pkt: Packet, now: float) -> list[Packet]:
        acked_end = min(pkt.ack, self.next_seq)
        acked = acked_end - self.base

        last = self.outstanding.get(acked_end - 1)
        if last is not None and last.send_count == 1 and now >= last.last_sent_at:
            sample = now - last.last_sent_at
            # 两道门：(1) 只采"上一次 ACK 之后才发出"的样本；(2) 样本不得超过
            # 当前 RTO 的两倍 —— 被丢包拉住的段，now - last_sent_at 里含着整段
            # 停顿，采进来会把 srtt 撑到秒级，之后每次丢包都多等一秒。
            if last.last_sent_at >= self._last_ack_at and sample <= 2.0 * self.rto:
                self._update_rto(sample)

        for seq in range(self.base, acked_end):
            self.outstanding.pop(seq, None)
        self.base = acked_end
        self.dup_acks = 0
        self._fast_retx_base = None
        self.cc.on_ack(acked)

        if self.srtt is not None:
            self.rto = self._clamp_rto(self.srtt + 4.0 * self.rttvar)
        self._last_ack_at = now
        return []

    def _fast_retransmit(self, now: float) -> list[Packet]:
        """三次重复 ACK：优先补发 SACK 缺口里最靠前的那个。"""
        self.cc.on_fast_retransmit()
        self.stats.fast_retransmits += 1
        self.dup_acks = 0
        self._fast_retx_base = self.base
        seq = self._first_missing()
        seg = self.outstanding.get(seq)
        if seg is None:
            return []
        return [self._retransmit(seg, now)]

    # ---------- 超时 ----------

    def scan_timeouts(self, now: float) -> list[Packet]:
        """检查 base 段的定时器；超时则按 mode 重传。"""
        if not self.outstanding:
            return []
        base_seg = self.outstanding.get(self.base)
        if base_seg is None:
            return []
        if now - base_seg.last_sent_at < self.rto:
            return []

        self.cc.on_timeout()
        self.stats.timeouts += 1
        self.dup_acks = 0
        targets = self._select_retransmit()
        # 指数退避，避免弱网下疯狂重传把链路打满
        self.rto = self._clamp_rto(self.rto * 2.0)
        self._backed_off = True
        return [self._retransmit(seg, now) for seg in targets]

    def _select_retransmit(self) -> list[Segment]:
        """按重传模式挑出要重发的段。"""
        unacked = sorted(self.outstanding.values(), key=lambda s: s.seq)
        if not unacked:
            return []
        if self.mode == "gobackn":
            return unacked

        covered: set[int] = set()
        for start, end in self.sack_blocks:
            covered.update(range(start, end))
        missing = [seg for seg in unacked if seg.seq not in covered]
        # base 段一定重传；其余只补 SACK 缺口
        return missing or unacked[:1]

    # ---------- 工具 ----------

    def _first_missing(self) -> int:
        covered: set[int] = set()
        for start, end in self.sack_blocks:
            covered.update(range(start, end))
        for seq in sorted(self.outstanding):
            if seq not in covered:
                return seq
        return self.base

    def _retransmit(self, seg: Segment, now: float) -> Packet:
        seg.last_sent_at = now
        seg.send_count += 1
        self.stats.packets_retransmitted += 1
        self.stats.bytes_retransmitted += len(seg.payload)
        return Packet(type=TYPE_DATA, seq=seg.seq, payload=seg.payload)

    def _update_rto(self, sample: float) -> None:
        """Jacobson/Karels 估算：srtt 与 rttvar 的滑动平均。"""
        if sample <= 0:
            return
        if self.srtt is None:
            self.srtt = sample
            self.rttvar = sample / 2.0
        else:
            self.rttvar = 0.75 * self.rttvar + 0.25 * abs(self.srtt - sample)
            self.srtt = 0.875 * self.srtt + 0.125 * sample
        self.rto = self._clamp_rto(self.srtt + 4.0 * self.rttvar)

    def _clamp_rto(self, value: float) -> float:
        return max(self.rto_min, min(self.rto_max, value))

    def seed_rtt(self, sample: float) -> None:
        """用握手 RTT 预置 srtt/rto。

        没有这一步时，链路上第一个数据段一旦丢失，只能等初始 0.3 秒超时；
        而实测 RTT 只有零点几毫秒，初始 RTO 大了三个数量级。
        """
        if sample <= 0:
            return
        self.srtt = sample
        self.rttvar = sample / 2.0
        self.rto = self._clamp_rto(self.srtt + 4.0 * self.rttvar)


class FixedSender(Sender):
    """固定窗口发送端，用于 A/B 对照。"""

    def __init__(self, cwnd: float = 8.0, **kwargs) -> None:
        super().__init__(congestion=FixedWindow(cwnd), **kwargs)
