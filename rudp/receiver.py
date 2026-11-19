"""接收端：乱序缓存 + 累积确认 + SACK 区间 + 接收窗口通告。"""

from __future__ import annotations

from typing import Callable, Optional

from .packet import Packet, TYPE_ACK, encode_sack


class Receiver:
    """维护"期望收到的下一个序号"，把乱序包按序交付给上层。

    - 序号 < next_expected：重复包，丢弃但仍回 ACK（否则对端会一直重传）
    - 序号 >= next_expected + window：超出窗口，丢弃（对端窗口通告失效）
    - 其余：进缓冲区，随后尽可能按序交付
    """

    def __init__(
        self,
        window: int = 64,
        on_deliver: Optional[Callable[[int, bytes], None]] = None,
    ) -> None:
        if window < 1:
            raise ValueError("接收窗口至少为 1")
        self.window = window
        self.on_deliver = on_deliver
        self.next_expected = 0
        self.buffer: dict[int, bytes] = {}
        self.stats = {"received": 0, "delivered": 0, "duplicates": 0, "out_of_window": 0}

    def on_data(self, pkt: Packet) -> Packet:
        """处理一个 DATA 报文，返回应当回送的 ACK。"""
        self.stats["received"] += 1
        seq = pkt.seq

        if seq < self.next_expected:
            self.stats["duplicates"] += 1
        elif seq >= self.next_expected + self.window:
            self.stats["out_of_window"] += 1
        elif seq in self.buffer:
            self.stats["duplicates"] += 1
        else:
            self.buffer[seq] = pkt.payload

        while self.next_expected in self.buffer:
            payload = self.buffer.pop(self.next_expected)
            if self.on_deliver is not None:
                self.on_deliver(self.next_expected, payload)
            self.stats["delivered"] += 1
            self.next_expected += 1

        return self.make_ack()

    def make_ack(self) -> Packet:
        return Packet(
            type=TYPE_ACK,
            ack=self.next_expected,
            window=self.free_slots,
            payload=encode_sack(self.sack_blocks()),
        )

    @property
    def free_slots(self) -> int:
        """还能接收多少个乱序包（用于窗口通告）。"""
        return max(0, self.window - len(self.buffer))

    def sack_blocks(self, limit: int = 3) -> list[tuple[int, int]]:
        """把缓冲区里已收到但未交付的序号压缩成区间，取前 limit 个。"""
        ranges: list[tuple[int, int]] = []
        for seq in sorted(self.buffer):
            if ranges and seq == ranges[-1][1]:
                ranges[-1] = (ranges[-1][0], seq + 1)
            else:
                ranges.append((seq, seq + 1))
        return ranges[:limit]

    @property
    def buffered(self) -> int:
        return len(self.buffer)

    def reset(self) -> None:
        self.next_expected = 0
        self.buffer.clear()
