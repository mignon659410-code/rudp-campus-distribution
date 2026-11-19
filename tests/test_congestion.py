"""拥塞控制：慢启动、拥塞避免、超时、快速重传。"""

from __future__ import annotations

import pytest

from rudp.congestion import CongestionController, FixedWindow


def test_slow_start_adds_one_per_ack():
    cc = CongestionController(cwnd=1.0, ssthresh=32.0)
    assert cc.state == "slow-start"
    cc.on_ack(1)
    assert cc.cwnd == 2.0
    cc.on_ack(1)
    assert cc.cwnd == 3.0


def test_slow_start_adds_acked_count():
    cc = CongestionController(cwnd=4.0, ssthresh=32.0)
    cc.on_ack(3)
    assert cc.cwnd == 7.0


def test_congestion_avoidance_adds_one_over_cwnd():
    cc = CongestionController(cwnd=32.0, ssthresh=32.0)
    assert cc.state == "congestion-avoidance"
    cc.on_ack(1)
    assert cc.cwnd == pytest.approx(32.0 + 1 / 32.0)


def test_timeout_halves_ssthresh_and_resets_cwnd():
    cc = CongestionController(cwnd=40.0, ssthresh=64.0)
    cc.on_timeout()
    assert cc.ssthresh == 20.0
    assert cc.cwnd == 1.0


def test_timeout_ssthresh_floor_is_two():
    cc = CongestionController(cwnd=2.0, ssthresh=8.0)
    cc.on_timeout()
    assert cc.ssthresh == 2.0


def test_fast_retransmit_halves_and_inflates_window():
    cc = CongestionController(cwnd=40.0, ssthresh=64.0)
    cc.on_fast_retransmit()
    assert cc.ssthresh == 20.0
    # 快速恢复：cwnd = ssthresh + 3，避免管道被抽干后退化成等超时
    assert cc.cwnd == 23.0
    assert cc.state == "fast-recovery"


def test_fast_recovery_exits_on_new_ack():
    cc = CongestionController(cwnd=40.0, ssthresh=64.0)
    cc.on_fast_retransmit()
    cc.on_ack(5)
    assert cc.cwnd == 20.0
    assert cc.in_recovery is False


def test_dup_ack_inflates_only_in_recovery():
    cc = CongestionController(cwnd=40.0, ssthresh=64.0)
    cc.on_dup_ack()
    assert cc.cwnd == 40.0  # 未进入恢复时不膨胀
    cc.on_fast_retransmit()
    before = cc.cwnd
    cc.on_dup_ack()
    assert cc.cwnd == before + 1.0


def test_timeout_clears_recovery():
    cc = CongestionController(cwnd=40.0, ssthresh=64.0)
    cc.on_fast_retransmit()
    cc.on_timeout()
    assert cc.in_recovery is False
    assert cc.cwnd == 1.0


def test_cwnd_clamped_to_max():
    cc = CongestionController(cwnd=256.0, ssthresh=1000.0, max_cwnd=256.0)
    cc.on_ack(10)
    assert cc.cwnd == 256.0


def test_ignore_non_positive_ack():
    cc = CongestionController(cwnd=10.0)
    cc.on_ack(0)
    assert cc.cwnd == 10.0


def test_fixed_window_is_static():
    fw = FixedWindow(8)
    for _ in range(10):
        fw.on_ack(1)
        fw.on_timeout()
        fw.on_fast_retransmit()
    assert fw.cwnd == 8.0
    assert fw.state == "fixed"
