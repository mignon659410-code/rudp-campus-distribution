"""弱网注入中继：在真实 socket 上复现"丢包 + 时延"。

拓扑::

    客户端  ->  :9100 (本代理)  ->  :9000 (RUDP 服务端)

链路仿真器（`rudp.link`）只能证明**协议逻辑**正确，不能证明**真实 socket 路径**
正确。这个中继补上后者：它真的是两个 UDP socket 在转发，只是每条报文会按概率被丢弃、
按配置被延迟，于是"真实网络下协议能不能跑通"成为一个可执行断言。

用法::

    python -m apps.server --port 9000 --shared shared
    python -m apps.lossy_proxy --listen 9100 --target 127.0.0.1:9000 --loss 0.05
    python -m apps.client --port 9100 --name demo.bin

注意：这里的时延用 `time.sleep` 实现，是逐包串行的近似；它适合演示与冒烟测试，
不适合做精细的带宽测量（那需要令牌桶 + 时间轮，属于进阶项）。
"""

from __future__ import annotations

import argparse
import random
import socket
import sys
import threading
import time


class LossyProxy:
    def __init__(
        self,
        listen: tuple[str, int],
        target: tuple[str, int],
        *,
        loss: float = 0.0,
        delay: float = 0.0,
        seed: int = 1,
        verbose: bool = False,
    ) -> None:
        self.listen = listen
        self.target = target
        self.loss = loss
        self.delay = delay
        self.verbose = verbose
        self.rng = random.Random(seed)
        self._rng_lock = threading.Lock()
        self.client_addr: tuple[str, int] | None = None
        self.front: socket.socket | None = None
        self.back: socket.socket | None = None
        self._stop = threading.Event()
        self.errors: list[str] = []

    def _should_drop(self) -> bool:
        if self.loss <= 0:
            return False
        # 单次访问 rng 即可，多线程下用锁保护随机源
        with self._rng_lock:
            return self.rng.random() < self.loss

    def _note(self, side: str, exc: BaseException) -> None:
        if not self._stop.is_set():
            self.errors.append(f"{side}: {type(exc).__name__}: {exc}")

    def _sleep(self) -> None:
        if self.delay > 0:
            time.sleep(self.delay)

    def _front_to_back(self) -> None:
        assert self.front is not None
        while not self._stop.is_set():
            try:
                raw, addr = self.front.recvfrom(65535)
            except OSError as exc:
                self._note("front", exc)
                return
            if self.client_addr is None:
                self.client_addr = addr
                self.back = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.back.connect(self.target)
                print(f"[proxy] 首个客户端 {addr} -> 目标 {self.target}", flush=True)
            if addr != self.client_addr:
                continue  # 只服务一个客户端
            if self._should_drop():
                continue
            self._sleep()
            try:
                self.back.send(raw)  # type: ignore[union-attr]
                if self.verbose:
                    print(f"[proxy] C->S {len(raw)}B", flush=True)
            except OSError as exc:
                self._note("front-send", exc)
                return

    def _back_to_front(self) -> None:
        while not self._stop.is_set():
            back = self.back
            if back is None:
                time.sleep(0.01)
                continue
            try:
                raw = back.recv(65535)
            except OSError as exc:
                self._note("back", exc)
                return
            if self._should_drop():
                continue
            self._sleep()
            try:
                assert self.front is not None
                self.front.sendto(raw, self.client_addr)  # type: ignore[arg-type]
                if self.verbose:
                    print(f"[proxy] S->C {len(raw)}B -> {self.client_addr}", flush=True)
            except OSError as exc:
                self._note("back-send", exc)
                return

    def close(self) -> None:
        """停掉转发线程并关闭套接字（幂等）。

        必须显式关闭：只置停止标志而不关 socket 的话，两个线程会一直阻塞在
        `recv` 上，旧代理会继续把残留报文转发给服务端，污染下一次测试。
        """
        self._stop.set()
        for sock in (self.front, self.back):
            try:
                if sock is not None:
                    sock.close()
            except OSError:
                pass
        self.front = None
        self.back = None

    def run(self) -> None:
        self.front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.front.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.front.bind(self.listen)
        print(
            f"[proxy] 监听 {self.listen[0]}:{self.listen[1]} -> {self.target[0]}:{self.target[1]}"
            f"（丢包 {self.loss:.0%}，时延 {self.delay * 1000:.0f} ms）",
            flush=True,
        )
        threads = [
            threading.Thread(target=self._front_to_back, daemon=True),
            threading.Thread(target=self._back_to_front, daemon=True),
        ]
        for thread in threads:
            thread.start()
        try:
            while any(t.is_alive() for t in threads):
                time.sleep(0.2)
        except KeyboardInterrupt:
            print("\n[proxy] 退出", flush=True)
        finally:
            self.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="UDP 弱网注入中继")
    parser.add_argument("--listen", default="127.0.0.1:9100")
    parser.add_argument("--target", default="127.0.0.1:9000")
    parser.add_argument("--loss", type=float, default=0.0)
    parser.add_argument("--delay", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    def split(value: str) -> tuple[str, int]:
        host, _, port = value.rpartition(":")
        return (host or "127.0.0.1", int(port))

    proxy = LossyProxy(
        split(args.listen),
        split(args.target),
        loss=args.loss,
        delay=args.delay,
        seed=args.seed,
        verbose=args.verbose,
    )
    proxy.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
