"""RUDP 报文编解码。

帧格式（网络字节序，固定头 16 字节 + 负载 + 4 字节 CRC32）：

    偏移  长度  字段      说明
    0     2     magic     固定 b"RU"
    2     1     version   协议版本，当前为 1
    3     1     type      1=DATA 2=ACK 3=SYN 4=SYNACK 5=FIN 6=FINACK
    4     4     seq       数据包序号，从 0 开始
    8     4     ack       累积确认号 = 期望收到的下一个序号
    12    2     window    接收端剩余空闲槽位（流量控制）
    14    2     length    负载长度
    16    N     payload   负载
    16+N  4     crc32     覆盖 header + payload

设计要点：
- 头里不放选项字段，SACK 信息放在 ACK 的 payload 里（`encode_sack`），
  这样 DATA 报文保持最紧凑，而 ACK 报文可以携带多个不连续区间。
- CRC32 覆盖 header + payload，用于发现位翻转；校验失败直接丢弃，
  由上层重传机制兜底（对应"检错靠校验、可靠靠重传"的分工）。
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field

MAGIC = b"RU"
VERSION = 1

TYPE_DATA = 1
TYPE_ACK = 2
TYPE_SYN = 3
TYPE_SYNACK = 4
TYPE_FIN = 5
TYPE_FINACK = 6

TYPE_NAMES = {
    TYPE_DATA: "DATA",
    TYPE_ACK: "ACK",
    TYPE_SYN: "SYN",
    TYPE_SYNACK: "SYNACK",
    TYPE_FIN: "FIN",
    TYPE_FINACK: "FINACK",
}

# magic(2s) version(B) type(B) seq(I) ack(I) window(H) length(H)
HEADER_FMT = "!2sBBIIHH"
HEADER_SIZE = struct.calcsize(HEADER_FMT)  # 16
CRC_FMT = "!I"
CRC_SIZE = struct.calcsize(CRC_FMT)  # 4
MAX_PAYLOAD = 65000


class ChecksumError(ValueError):
    """CRC32 校验失败。"""


class ProtocolError(ValueError):
    """报文不符合协议约定。"""


@dataclass
class Packet:
    """一个 RUDP 报文。"""

    type: int
    seq: int = 0
    ack: int = 0
    window: int = 0
    payload: bytes = field(default=b"")

    @property
    def type_name(self) -> str:
        return TYPE_NAMES.get(self.type, f"UNKNOWN({self.type})")

    @property
    def size(self) -> int:
        return HEADER_SIZE + CRC_SIZE + len(self.payload)

    def encode(self) -> bytes:
        if len(self.payload) > MAX_PAYLOAD:
            raise ProtocolError(f"负载过大：{len(self.payload)} > {MAX_PAYLOAD}")
        header = struct.pack(
            HEADER_FMT, MAGIC, VERSION, self.type, self.seq, self.ack, self.window, len(self.payload)
        )
        body = header + self.payload
        crc = zlib.crc32(body) & 0xFFFFFFFF
        return body + struct.pack(CRC_FMT, crc)

    @classmethod
    def decode(cls, raw: bytes) -> "Packet":
        if len(raw) < HEADER_SIZE + CRC_SIZE:
            raise ProtocolError(f"报文过短：{len(raw)} 字节")
        magic, version, ptype, seq, ack, window, length = struct.unpack(
            HEADER_FMT, raw[:HEADER_SIZE]
        )
        if magic != MAGIC:
            raise ProtocolError(f"魔数错误：{magic!r}")
        if version != VERSION:
            raise ProtocolError(f"版本不支持：{version}")
        end = HEADER_SIZE + length
        if len(raw) < end + CRC_SIZE:
            raise ProtocolError("负载被截断")
        body = raw[:end]
        (crc,) = struct.unpack(CRC_FMT, raw[end : end + CRC_SIZE])
        if zlib.crc32(body) & 0xFFFFFFFF != crc:
            raise ChecksumError("CRC32 校验失败")
        return cls(
            type=ptype,
            seq=seq,
            ack=ack,
            window=window,
            payload=body[HEADER_SIZE:],
        )


def encode_sack(blocks) -> bytes:
    """把 SACK 区间列表编码成 ACK 负载。

    区间语义为 [start, end)，即"已收到但尚未交付"的连续序号段。
    """
    items = list(blocks)[:255]
    parts = [struct.pack("!B", len(items))]
    for start, end in items:
        parts.append(struct.pack("!II", start, end))
    return b"".join(parts)


def decode_sack(payload: bytes) -> list[tuple[int, int]]:
    """解析 ACK 负载中的 SACK 区间；空负载或格式不符时返回空列表。"""
    if not payload:
        return []
    count = payload[0]
    need = 1 + 8 * count
    if len(payload) < need:
        return []
    blocks = []
    for i in range(count):
        start, end = struct.unpack("!II", payload[1 + 8 * i : 9 + 8 * i])
        if end > start:
            blocks.append((start, end))
    return blocks
