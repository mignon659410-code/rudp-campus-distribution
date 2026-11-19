"""接收端：按序交付、乱序缓存、重复/越窗统计、窗口通告。"""

from __future__ import annotations

from rudp.packet import TYPE_DATA, Packet, decode_sack
from rudp.receiver import Receiver


def make_receiver(window: int = 8):
    delivered: list[tuple[int, bytes]] = []
    rx = Receiver(window=window, on_deliver=lambda seq, data: delivered.append((seq, data)))
    return rx, delivered


def data(seq: int, payload: bytes = b"x") -> Packet:
    return Packet(type=TYPE_DATA, seq=seq, payload=payload)


def test_in_order_delivery():
    rx, delivered = make_receiver()
    ack = rx.on_data(data(0, b"a"))
    rx.on_data(data(1, b"b"))
    assert delivered == [(0, b"a"), (1, b"b")]
    assert ack.ack == 1  # 第一个 ACK 期望 1
    assert rx.next_expected == 2
    assert rx.stats["received"] == 2
    assert rx.stats["delivered"] == 2


def test_out_of_order_buffered_then_flushed():
    rx, delivered = make_receiver(window=8)
    rx.on_data(data(2, b"c"))
    assert delivered == []
    assert rx.buffered == 1

    ack = rx.on_data(data(0, b"a"))
    assert delivered == [(0, b"a")]
    assert ack.ack == 1  # 1 还缺

    ack = rx.on_data(data(1, b"b"))
    assert delivered == [(0, b"a"), (1, b"b"), (2, b"c")]
    assert ack.ack == 3
    assert rx.buffered == 0


def test_duplicate_still_acked():
    rx, delivered = make_receiver()
    rx.on_data(data(0, b"a"))
    ack = rx.on_data(data(0, b"a"))
    assert rx.stats["duplicates"] == 1
    assert ack.ack == 1
    assert delivered == [(0, b"a")]


def test_buffered_duplicate_counted():
    rx, _ = make_receiver(window=8)
    rx.on_data(data(3, b"d"))
    rx.on_data(data(3, b"d"))
    assert rx.stats["duplicates"] == 1
    assert rx.buffered == 1


def test_out_of_window_dropped():
    rx, delivered = make_receiver(window=4)
    ack = rx.on_data(data(10, b"far"))
    assert rx.stats["out_of_window"] == 1
    assert rx.buffered == 0
    assert delivered == []
    assert ack.ack == 0


def test_window_advertisement_shrinks():
    rx, _ = make_receiver(window=4)
    ack = rx.make_ack()
    assert ack.window == 4
    rx.on_data(data(1))
    rx.on_data(data(2))
    assert rx.free_slots == 2
    assert rx.make_ack().window == 2


def test_sack_blocks_merged_ranges():
    rx, _ = make_receiver(window=16)
    for seq in (1, 2, 3, 5, 7, 8):
        rx.on_data(data(seq))
    blocks = rx.sack_blocks()
    assert blocks == [(1, 4), (5, 6), (7, 9)]
    assert decode_sack(rx.make_ack().payload) == blocks


def test_sack_limit():
    rx, _ = make_receiver(window=16)
    for seq in (1, 3, 5, 7, 9):
        rx.on_data(data(seq))
    assert len(rx.sack_blocks(limit=2)) == 2


def test_reset():
    rx, _ = make_receiver()
    rx.on_data(data(0))
    rx.reset()
    assert rx.next_expected == 0
    assert rx.buffered == 0
