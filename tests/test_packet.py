"""报文层：编解码、校验、SACK 编码。"""

from __future__ import annotations

import struct

import pytest

from rudp.packet import (
    CRC_SIZE,
    HEADER_SIZE,
    MAX_PAYLOAD,
    TYPE_ACK,
    TYPE_DATA,
    ChecksumError,
    Packet,
    ProtocolError,
    decode_sack,
    encode_sack,
)


def test_header_size_is_16():
    # 16 字节头是一个有意的设计：2+1+1+4+4+2+2
    assert HEADER_SIZE == 16
    assert CRC_SIZE == 4


def test_encode_decode_roundtrip():
    original = Packet(type=TYPE_DATA, seq=7, ack=3, window=12, payload=b"hello")
    raw = original.encode()
    assert len(raw) == HEADER_SIZE + CRC_SIZE + 5
    assert original.size == len(raw)

    decoded = Packet.decode(raw)
    assert decoded.type == TYPE_DATA
    assert decoded.seq == 7
    assert decoded.ack == 3
    assert decoded.window == 12
    assert decoded.payload == b"hello"


def test_empty_payload_roundtrip():
    decoded = Packet.decode(Packet(type=TYPE_ACK, ack=9).encode())
    assert decoded.payload == b""
    assert decoded.ack == 9


def test_type_name():
    assert Packet(type=TYPE_DATA).type_name == "DATA"
    assert Packet(type=TYPE_ACK).type_name == "ACK"
    assert Packet(type=99).type_name == "UNKNOWN(99)"


def test_decode_too_short():
    with pytest.raises(ProtocolError):
        Packet.decode(b"RU")


def test_decode_bad_magic():
    raw = bytearray(Packet(type=TYPE_DATA, payload=b"x").encode())
    raw[0:2] = b"XX"
    with pytest.raises(ProtocolError):
        Packet.decode(bytes(raw))


def test_decode_corrupted_payload_raises_checksum_error():
    raw = bytearray(Packet(type=TYPE_DATA, payload=b"abcdef").encode())
    raw[HEADER_SIZE] ^= 0xFF
    with pytest.raises(ChecksumError):
        Packet.decode(bytes(raw))


def test_truncated_payload():
    raw = Packet(type=TYPE_DATA, payload=b"0123456789").encode()
    with pytest.raises(ProtocolError):
        Packet.decode(raw[:-6])


def test_payload_too_large():
    with pytest.raises(ProtocolError):
        Packet(type=TYPE_DATA, payload=b"x" * (MAX_PAYLOAD + 1)).encode()


def test_sack_roundtrip():
    blocks = [(1, 3), (5, 6), (9, 12)]
    raw = encode_sack(blocks)
    # 1 字节计数 + 3 个 8 字节区间
    assert len(raw) == 1 + 8 * 3
    assert decode_sack(raw) == blocks


def test_sack_ignores_inverted_ranges():
    raw = struct.pack("!B", 1) + struct.pack("!II", 5, 5)
    assert decode_sack(raw) == []


def test_sack_empty_and_truncated():
    assert decode_sack(b"") == []
    assert decode_sack(struct.pack("!B", 2)) == []  # 只声明了两块但没有数据
