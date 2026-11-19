"""应用层程序集合。

- `fileproto`：控制行协议与文件工具
- `server`   ：RUDP 文件分发服务端
- `client`   ：RUDP 文件分发客户端（断点续传 + 校验）
- `bench`    ：对照实验（回退N vs 选择重传、固定窗口 vs AIMD、RUDP vs TCP）
- `lossy_proxy`：真实 socket 上的弱网注入中继
"""
