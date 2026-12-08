"""真实 UDP socket 之上的连接封装。

两种用法：
- 阻塞式（客户端、单客户端服务端）：`connect()` / `sendall()` / `recv_exact()`
- 事件式（多路复用服务端）：`feed()` 处理收到的原始报文，`poll()` 取出待发报文，
  由调用方决定往哪个地址发 —— 这样可以在一个 socket 上同时服务多个对端。

注意：本实现不接管 UDP 的端口复用与连接状态，`peer` 必须在收到第一个报文后确定。
"""

from __future__ import annotations

import socket
import time
from typing import Optional

from .packet import (
    Packet,
    TYPE_ACK,
    TYPE_DATA,
    TYPE_FIN,
    TYPE_FINACK,
    TYPE_SYN,
    TYPE_SYNACK,
)
from .receiver import Receiver
from .sender import Sender


class RudpConnection:
    def __init__(
        self,
        sock: socket.socket,
        peer: Optional[tuple[str, int]] = None,
        *,
        is_client: bool = True,
        mss: int = 1200,
        window: int = 64,
        mode: str = "selective",
        rto_init: float = 0.30,
        rto_min: float = 0.05,
        congestion=None,
        idle_timeout: float = 0.0,
    ) -> None:
        self.sock = sock
        self.peer = peer
        self.is_client = is_client
        self.tx = Sender(
            congestion,
            mode=mode,
            mss=mss,
            rto_init=rto_init,
            rto_min=rto_min,
            peer_window=window,
        )
        self.rx = Receiver(window=window, on_deliver=self._deliver)
        self.inbuf = bytearray()
        self.last_ctrl: Optional[Packet] = None
        self.bytes_received = 0
        self._synack_at: Optional[float] = None
        # 对端静默超过这么多秒即判定失联（0 表示不检测）。
        # 用途：客户端被强杀时，服务端不会一直重传等满 12 次超时。
        self.idle_timeout = float(idle_timeout)
        self._last_rx = self._now()

    # ---------- 底层收发 ----------

    @staticmethod
    def _now() -> float:
        return time.monotonic()

    def _deliver(self, seq: int, payload: bytes) -> None:
        self.inbuf.extend(payload)
        self.bytes_received += len(payload)

    def _send_packet(self, pkt: Packet) -> None:
        if self.peer is None:
            return
        self.sock.sendto(pkt.encode(), self.peer)

    def _check_idle(self) -> None:
        """对端长时间没有任何报文就抛 ConnectionError。"""
        if self.idle_timeout > 0 and (self._now() - self._last_rx) > self.idle_timeout:
            raise ConnectionError(
                f"对端 {self.peer} 静默超过 {self.idle_timeout:.1f} 秒，判定失联"
            )

    def feed(self, raw: bytes, addr=None) -> list[Packet]:
        """处理一个收到的原始报文，返回需要立即回送的报文。"""
        self._last_rx = self._now()
        try:
            pkt = Packet.decode(raw)
        except ValueError:
            return []  # 校验失败/格式错误一律丢弃，交给重传兜底

        if self.peer is None and addr is not None:
            # 服务端只在收到 SYN 时确认对端：迟到的 ACK/FIN（例如上一次会话
            # 残留的重传）不能把一个还没握手的新会话绑到错误的地址上。
            if self.is_client or pkt.type == TYPE_SYN:
                self.peer = addr
            else:
                return []
        elif addr is not None and addr != self.peer:
            return []  # 不是当前会话对端发来的报文，一律丢弃

        if pkt.type == TYPE_DATA:
            return [self.rx.on_data(pkt)]
        if pkt.type == TYPE_ACK:
            if self.tx.srtt is None and self._synack_at is not None:
                # 服务端用 SYNACK→ACK 的间隔预置 RTT，避免初始 RTO(0.3s)
                # 在回环这种亚毫秒链路上直接放大成秒级停顿。
                self.tx.seed_rtt(max(self._now() - self._synack_at, 1e-4))
            return self.tx.on_ack(pkt, self._now())
        if pkt.type in (TYPE_SYN, TYPE_SYNACK, TYPE_FIN, TYPE_FINACK):
            self.last_ctrl = pkt
            if pkt.type == TYPE_SYN and not self.is_client:
                self._synack_at = self._now()
                return [Packet(type=TYPE_SYNACK)]
        return []

    def poll(self, now: Optional[float] = None) -> list[Packet]:
        """取出当前可以发送的新数据与超时重传报文。"""
        t = self._now() if now is None else now
        out = self.tx.send_new(t)
        out.extend(self.tx.scan_timeouts(t))
        return out

    # ---------- 阻塞式驱动 ----------

    def _pump(self, timeout: float = 0.02, batch: int = 256) -> None:
        """收一轮报文 + 发一轮数据。

        关键点：`recvfrom` 之后要把内核缓冲区里的报文**一次取完**（非阻塞批量取）。
        如果每次 `_pump` 只处理一个报文，吞吐上限就被压在「1 个 MSS / timeout」上
        （实测 20ms 超时下只有 ~60 KB/s），这也是最初真实 socket 端到端测试
        慢到几分钟的根本原因。
        """
        self.sock.settimeout(timeout)
        received: list[tuple[bytes, tuple[str, int]]] = []
        try:
            received.append(self.sock.recvfrom(65535))
        except (BlockingIOError, socket.timeout, ConnectionResetError):
            pass
        if received:
            self.sock.settimeout(0.0)  # 非阻塞：把积压报文都取完
            while len(received) < batch:
                try:
                    received.append(self.sock.recvfrom(65535))
                except (BlockingIOError, socket.timeout, ConnectionResetError):
                    break

        now = self._now()
        for raw, addr in received:
            for pkt in self.feed(raw, addr):
                self._send_packet(pkt)
        for pkt in self.poll(now):
            self._send_packet(pkt)

    # ---------- 连接管理 ----------

    def connect(self, timeout: float = 10.0, retry: float = 0.5) -> bool:
        """三次握手（客户端）。"""
        deadline = self._now() + timeout
        syn = Packet(type=TYPE_SYN)
        while self._now() < deadline:
            self._send_packet(syn)
            sent_at = self._now()
            attempt_end = min(deadline, self._now() + retry)
            while self._now() < attempt_end:
                self._pump(0.05)
                if self.last_ctrl is not None and self.last_ctrl.type == TYPE_SYNACK:
                    self._send_packet(Packet(type=TYPE_ACK))
                    # 用握手往返时间预置 RTO，避免首个数据段丢失时白等 0.3 秒
                    self.tx.seed_rtt(max(self._now() - sent_at, 1e-4))
                    return True
        return False

    def accept(self, timeout: float = 30.0) -> bool:
        """等待客户端握手（服务端）。"""
        deadline = self._now() + timeout
        while self._now() < deadline:
            self._pump(0.1)
            if self.last_ctrl is not None and self.last_ctrl.type == TYPE_SYN:
                return True
        return False

    def close(self) -> None:
        try:
            self._send_packet(Packet(type=TYPE_FIN))
        except OSError:
            pass

    # ---------- 数据收发 ----------

    def sendall(self, data: bytes, deadline: float = 300.0) -> None:
        if not data:
            return
        self.tx.enqueue(data)
        end = self._now() + deadline
        while not self.tx.is_done:
            if self._now() > end:
                raise TimeoutError(f"发送超时，仍有 {self.tx.pending_bytes} 字节未发出")
            self._check_idle()
            self._pump(0.02)

    def recv_exact(self, n: int, deadline: float = 300.0) -> bytes:
        end = self._now() + deadline
        while len(self.inbuf) < n:
            if self._now() > end:
                raise TimeoutError(f"接收超时，期望 {n} 字节，已收 {len(self.inbuf)}")
            self._check_idle()
            self._pump(0.02)
        out = bytes(self.inbuf[:n])
        del self.inbuf[:n]
        return out

    def recv_line(self, deadline: float = 120.0, max_len: int = 1 << 20) -> bytes:
        """读取一行（以 \\n 结尾），用于控制协议。"""
        end = self._now() + deadline
        while True:
            idx = self.inbuf.find(b"\n")
            if idx >= 0:
                line = bytes(self.inbuf[:idx])
                del self.inbuf[: idx + 1]
                return line
            if len(self.inbuf) > max_len:
                raise ValueError("控制行过长，可能不是本协议的报文")
            if self._now() > end:
                raise TimeoutError("等待控制行超时")
            self._pump(0.02)
