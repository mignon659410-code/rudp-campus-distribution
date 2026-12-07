# RUDP 实验原始证据

| 文件 | 核对内容 |
|---|---|
| E-handshake.pcapng | UDP 9000，三次握手 |
| E-fast-retransmit.pcapng | UDP 9001，Seq=12、重复 ACK、SACK 与快速重传 |
| E-timeout.pcapng | UDP 9002，Seq=0 的超时重传 |
| F-resume.pcapng | UDP 9003，续传会话开头与 RESUME 请求 |
| E-F-frames.json | 各现象对应的文件与帧号 |
| E-events.json | 定点丢包、发送端判定、文件 SHA-256 |
| F-resume.log / F-resume.json | .part 长度、应用偏移、实际发送字节及 SHA-256 |

Wireshark 可以直接打开 PCAPNG。若需展开 RUDP 字段，在本证据目录运行：

```powershell
& 'C:\Program Files\Wireshark\Wireshark.exe' -r .\E-fast-retransmit.pcapng -X lua_script:course-rudp.lua -Y 'udp.port == 9001'
```

从仓库根目录运行 `reproduce-e-f.py packets <交付目录>` 可重现实验 E。`resume <交付目录>` 复现 F，保留部分文件并重新运行客户端。该脚本读取进程级 TEMP 作为临时目录。另用管理员 Python 进程运行 `capture_loopback.py` 可采集限定端口的原始回环 IPv4 数据，最长 210 秒。采集 F 时设定普通实验进程的 `RUDP_RESUME_PORT=9003`。可用 TShark 按端口和帧号筛选成独立的 PCAPNG。报文摘录图直接取自这些原始证据。
