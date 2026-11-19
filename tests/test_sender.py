"""发送端：窗口、ACK 前移、RTO 估算、超时重传、快速重传、两种重传模式。"""

from __future__ import annotations

import pytest

from rudp.congestion import CongestionController, FixedWindow
from rudp.packet import TYPE_ACK, Packet, encode_sack
from rudp.sender import FixedSender, Sender


def fill(sender: Sender, count: int) -> list[Packet]:
    """让发送端一次发满 count 个段。"""
    sender.enqueue(b"x" * (sender.mss * count))
    return sender.send_new(0.0)


def ack(ack_no: int, window: int = 8, sack: tuple[tuple[int, int], ...] = ()) -> Packet:
    return Packet(type=TYPE_ACK, ack=ack_no, window=window, payload=encode_sack(sack))


def test_enqueue_splits_into_mss():
    sender = Sender(mss=10)
    sender.enqueue(b"a" * 25)
    assert len(sender.pending) == 3
    assert [len(p) for p in sender.pending] == [10, 10, 5]
    assert sender.stats.total_bytes == 25


def test_send_new_respects_cwnd():
    sender = Sender(mss=10)  # 默认 cwnd = 1
    sender.enqueue(b"x" * 100)
    packets = sender.send_new(0.0)
    assert len(packets) == 1
    assert packets[0].seq == 0


def test_send_new_respects_peer_window():
    sender = Sender(FixedWindow(10.0), mss=10, peer_window=3)
    sender.enqueue(b"x" * 100)
    assert len(sender.send_new(0.0)) == 3


def test_ack_advances_base_and_frees_window():
    sender = Sender(FixedWindow(4.0), mss=10)
    packets = fill(sender, 4)
    assert sender.in_flight == 4

    sender.on_ack(ack(ack_no=2), now=0.01)
    assert sender.base == 2
    assert sender.in_flight == 2
    assert [p.seq for p in packets] == [0, 1, 2, 3]


def test_is_done_after_all_acked():
    sender = Sender(FixedWindow(2.0), mss=10)
    fill(sender, 2)
    assert not sender.is_done
    sender.on_ack(ack(ack_no=2), now=0.01)
    assert sender.is_done


def test_pending_bytes_tracks_queue():
    sender = Sender(mss=10)
    sender.enqueue(b"x" * 25)
    assert sender.pending_bytes == 25
    sender.send_new(0.0)
    assert sender.pending_bytes == 15


def test_rto_estimated_from_rtt_sample():
    sender = Sender(mss=10, rto_init=0.3)
    sender.enqueue(b"x" * 10)
    sender.send_new(0.0)
    sender.on_ack(ack(ack_no=1), now=0.5)  # RTT = 0.5s
    # 首次采样：srtt=0.5, rttvar=0.25 → rto = 0.5 + 4*0.25 = 1.5
    assert sender.srtt == pytest.approx(0.5)
    assert sender.rttvar == pytest.approx(0.25)
    assert sender.rto == pytest.approx(1.5)


def test_timeout_triggers_gobackn_retransmit_all():
    sender = Sender(FixedWindow(4.0), mss=10, rto_init=0.1, mode="gobackn")
    fill(sender, 4)
    packets = sender.scan_timeouts(now=0.2)
    assert [p.seq for p in packets] == [0, 1, 2, 3]
    assert sender.stats.timeouts == 1
    assert sender.stats.packets_retransmitted == 4


def test_timeout_selective_only_fills_sack_holes():
    sender = Sender(FixedWindow(4.0), mss=10, rto_init=0.1, mode="selective")
    fill(sender, 4)
    # 对端已经收到 1、2、3，只有 0 丢了
    sender.on_ack(ack(ack_no=0, sack=((1, 4),)), now=0.0)
    packets = sender.scan_timeouts(now=0.2)
    assert [p.seq for p in packets] == [0]


def test_timeout_backs_off_rto():
    sender = Sender(FixedWindow(2.0), mss=10, rto_init=0.1, rto_max=8.0)
    fill(sender, 2)
    before = sender.rto
    sender.scan_timeouts(now=0.2)
    assert sender.rto == pytest.approx(min(before * 2, 8.0))


def test_scan_timeouts_noop_before_rto():
    sender = Sender(FixedWindow(2.0), mss=10, rto_init=0.5)
    fill(sender, 2)
    assert sender.scan_timeouts(now=0.1) == []


def test_fast_retransmit_after_three_dup_acks():
    sender = Sender(CongestionController(cwnd=4.0, ssthresh=16.0), mss=10)
    fill(sender, 4)
    assert sender.on_ack(ack(ack_no=0), now=0.01) == []
    assert sender.on_ack(ack(ack_no=0), now=0.02) == []
    packets = sender.on_ack(ack(ack_no=0), now=0.03)
    assert [p.seq for p in packets] == [0]
    assert sender.stats.fast_retransmits == 1
    assert sender.cwnd == 5.0  # ssthresh=2，快速恢复膨胀 +3

    # 同一个 base 不会因为持续收到重复 ACK 而反复快速重传（否则 cwnd 被反复砍半）
    for i in range(3):
        assert sender.on_ack(ack(ack_no=0), now=0.04 + i * 0.01) == []
    assert sender.stats.fast_retransmits == 1


def test_peer_window_zero_does_not_deadlock():
    sender = Sender(FixedWindow(4.0), mss=10)
    fill(sender, 4)
    sender.on_ack(ack(ack_no=0, window=0), now=0.01)
    assert sender.peer_window == 1


def test_retransmit_ratio():
    sender = Sender(FixedWindow(2.0), mss=10, rto_init=0.1, mode="gobackn")
    fill(sender, 2)
    sender.scan_timeouts(now=0.2)
    assert sender.stats.bytes_retransmitted == 20
    assert sender.stats.bytes_sent == 20
    assert sender.stats.retransmit_ratio == pytest.approx(1.0)


def test_invalid_mode_rejected():
    with pytest.raises(ValueError):
        Sender(mode="unknown")


def test_fixed_sender_uses_fixed_window():
    sender = FixedSender(cwnd=5.0, mss=10)
    sender.enqueue(b"x" * 100)
    assert len(sender.send_new(0.0)) == 5
    sender.on_ack(ack(ack_no=5), now=0.1)
    assert sender.cwnd == 5.0
