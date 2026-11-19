"""协议常量与默认参数（全项目只在这里改默认值）。"""

from .packet import (
    HEADER_SIZE,
    TYPE_ACK,
    TYPE_DATA,
    TYPE_FIN,
    TYPE_FINACK,
    TYPE_SYN,
    TYPE_SYNACK,
)

PROTOCOL_VERSION = 1

# 单个数据包的最大负载。1472 - 20(IP) - 8(UDP) - 20(RUDP 头) ≈ 1424，
# 取 1200 留出余量，避免在隧道/VPN 场景下被 IP 分片。
MSS = 1200

# 接收窗口（槽位个数）。窗口越大带宽利用率越高，但乱序缓存占内存越多。
RECV_WINDOW = 64

# 重传定时器参数：初始值、下限、上限（秒）
RTO_INIT = 0.30
RTO_MIN = 0.05
RTO_MAX = 8.0

# 同一连接的最大连续超时次数，超过即判定对端失联
MAX_TIMEOUTS = 12

# 默认服务端口
DEFAULT_PORT = 9000

# 分发系统的分块大小（应用层分块，与 MSS 无关）
CHUNK_SIZE = 64 * 1024

__all__ = [
    "PROTOCOL_VERSION",
    "MSS",
    "RECV_WINDOW",
    "RTO_INIT",
    "RTO_MIN",
    "RTO_MAX",
    "MAX_TIMEOUTS",
    "DEFAULT_PORT",
    "CHUNK_SIZE",
    "HEADER_SIZE",
    "TYPE_DATA",
    "TYPE_ACK",
    "TYPE_SYN",
    "TYPE_SYNACK",
    "TYPE_FIN",
    "TYPE_FINACK",
]
