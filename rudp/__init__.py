"""RUDP：基于 UDP 的自定义可靠传输协议。

对外只暴露这几样东西，其余都是内部实现细节：

    from rudp import Packet, Sender, Receiver, CongestionController, SimulatedLink, RudpConnection
"""

from .congestion import CongestionController, FixedWindow
from .connection import RudpConnection
from .link import LinkConfig, SimulatedLink
from .packet import (
    ChecksumError,
    Packet,
    ProtocolError,
    TYPE_ACK,
    TYPE_DATA,
    TYPE_FIN,
    TYPE_FINACK,
    TYPE_SYN,
    TYPE_SYNACK,
    decode_sack,
    encode_sack,
)
from .protocol import MSS, PROTOCOL_VERSION, RECV_WINDOW
from .receiver import Receiver
from .sender import FixedSender, Sender, SenderStats

__version__ = "0.1.0"

__all__ = [
    "Packet",
    "ChecksumError",
    "ProtocolError",
    "encode_sack",
    "decode_sack",
    "TYPE_DATA",
    "TYPE_ACK",
    "TYPE_SYN",
    "TYPE_SYNACK",
    "TYPE_FIN",
    "TYPE_FINACK",
    "Sender",
    "FixedSender",
    "SenderStats",
    "Receiver",
    "CongestionController",
    "FixedWindow",
    "SimulatedLink",
    "LinkConfig",
    "RudpConnection",
    "MSS",
    "RECV_WINDOW",
    "PROTOCOL_VERSION",
    "__version__",
]
