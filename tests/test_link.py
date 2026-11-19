"""链路仿真：无丢包/有丢包/不同重传模式的端到端行为。"""

from __future__ import annotations

from rudp.link import SimulatedLink


def make_link(**kwargs) -> SimulatedLink:
    defaults = dict(loss=0.0, delay=0.005, seed=1, mss=512, window=16, mode="selective")
    defaults.update(kwargs)
    return SimulatedLink(**defaults)


def test_lossless_transfer_is_complete():
    payload = b"hello ru-dp" * 100
    result = make_link().transfer(payload)
    assert result["complete"]
    assert result["data"] == payload
    assert result["packets_retransmitted"] == 0
    assert result["receiver"]["duplicates"] == 0


def test_single_byte_transfer():
    result = make_link().transfer(b"Z")
    assert result["complete"]
    assert result["data"] == b"Z"


def test_empty_payload_transfer():
    result = make_link().transfer(b"")
    assert result["complete"]
    assert result["data"] == b""


def test_lossy_transfer_still_completes():
    result = make_link(loss=0.10, seed=7, max_time=60.0).transfer(b"x" * 30000)
    assert result["complete"], f"未完成：{result}"
    assert result["data"] == b"x" * 30000
    assert result["packets_retransmitted"] > 0


def test_gobackn_also_completes_but_retransmits_more():
    payload = b"y" * 20000
    # 单个 seed 下两种模式的重传量可能只差一两段，取多个 seed 求总，
    # 断言"回退 N 整体上重传更多"才有统计意义。
    sel = gbn = 0
    for seed in (3, 5, 7):
        selective = make_link(loss=0.08, seed=seed, mode="selective").transfer(payload)
        gobackn = make_link(loss=0.08, seed=seed, mode="gobackn").transfer(payload)
        assert selective["complete"] and gobackn["complete"]
        sel += selective["bytes_retransmitted"]
        gbn += gobackn["bytes_retransmitted"]
    assert gbn >= sel


def test_cwnd_trace_recorded():
    result = make_link(loss=0.02, seed=5).transfer(b"z" * 20000)
    trace = result["cwnd_trace"]
    assert trace
    assert all(cwnd > 0 for _, cwnd in trace)
    assert trace[0][1] > 1.0  # 慢启动第一轮之后窗口就应大于 1


def test_fixed_window_keeps_cwnd_constant():
    result = make_link(fixed_window=4.0, loss=0.03).transfer(b"w" * 8000)
    assert result["complete"]
    assert result["final_cwnd"] == 4.0


def test_same_seed_is_deterministic():
    payload = b"d" * 12000
    first = make_link(loss=0.05, seed=11).transfer(payload)
    second = make_link(loss=0.05, seed=11).transfer(payload)
    assert first["duration"] == second["duration"]
    assert first["bytes_retransmitted"] == second["bytes_retransmitted"]
    assert first["timeouts"] == second["timeouts"]


def test_jitter_and_duplicate_acks_are_handled():
    result = make_link(
        loss=0.03, jitter=0.3, duplicate=0.1, seed=13, max_time=60.0
    ).transfer(b"j" * 6000)
    assert result["complete"]
    assert result["data"] == b"j" * 6000
