# 基于 UDP 的自定义可靠传输协议与校园机房大文件分发系统

| 项目 | 内容 |
|---|---|
| 课程 | 计算机网络实验 |
| 组号与指导教师 | 待补 |
| 成员姓名、学号 | 刘子杨（组长）、纪景瑞、黎博文（学号待补） |
| 完成日期 | 2026-12-07 |
| 代码版本 | [rudp-campus-distribution · 3ef2680](https://github.com/mignon659410-code/rudp-campus-distribution/tree/3ef2680820010b886fb9d78b9b46f384293d47d1) |

## 1. 选题背景

校园机房需要批量分发镜像和课件，网络丢包和下载中断会增加传输成本。本项目在 UDP 上实现可靠传输，再实现支持完整性验证与断点续传的文件分发服务。

## 2. 需求与验收

| 需求 | 对应证据 |
|---|---|
| 丢包下完整交付 | A 的仿真对比，D 的真实 UDP 传输与 SHA-256 |
| 选择性重传、拥塞窗口控制 | A 的重传率、B 的窗口轨迹、E 的重传与 SACK |
| 分块校验和续传 | F 的 100 MiB 文件、偏移、服务端剩余发送量与哈希 |
| 可复现 | 基准 JSON、运行日志、原始 PCAPNG 和帧索引 |

## 3. 协议设计

RUDP 首部固定 16 字节，由魔数、版本、类型、发送序号、累计确认、接收窗口和负载长度组成。CRC32 位于负载之后。接收端缓存乱序数据，缺口补齐后按序交付。ACK 可附带若干左闭右开的 SACK 区间。发送端以段为单位维护发送窗口，三个重复 ACK 可触发快速重传，超时路径根据 RTT 估计与 RTO 调度重传。AIMD 在拥塞避免中增加窗口，检测到丢失时降低窗口。

![RUDP 首部](images/02-1-packet-format.png)

握手为 SYN → SYNACK → ACK。文件协议在连接上发送 GET 或 RESUME。每条连接维护独立的传输层序号，续传位置由应用层字节偏移表示。

| 维度 | 项目 RUDP | TCP |
|---|---|---|
| 实现 | 用户态 Python，使用 UDP 套接字 | 内核协议 |
| 序号 | 按段计数 | 按字节计数 |
| 窗口 | 按段限制 | 按字节限制 |
| SACK | ACK 负载中的段区间 | 可协商的选项 |
| 检错 | RUDP CRC32，文件层另用 SHA-256 | TCP 校验和，文件层校验由应用决定 |
| 会话 | 当前文件服务串行 | 多条连接可独立运行 |

## 4. 实现结构

`rudp/packet.py` 负责报文编解码。`rudp/sender.py`、`rudp/receiver.py` 和 `rudp/congestion.py` 维护可靠传输状态。`rudp/connection.py` 对接 UDP 套接字。`apps/server.py` 和 `apps/client.py` 维护文件请求、数据流和断点。

一次下载依次经过握手、GET、返回大小和 SHA-256、文件分块传输、写入 `.part`、最终校验和改名。续传用 `RESUME 文件名 偏移` 从部分文件的尾部继续。

## 5. 实验与结果

### 5.1 环境与自检

Windows 11 x64（内部版本 22000），Intel Core i7-12700H，16 GiB 内存，Python 3.11.4。A、B 使用固定种子仿真，C、D、E、F 使用本机回环。D 使用项目的 UDP 中继。E、F 用 Windows IPv4 原始套接字采集，使用 Wireshark 5.0.0 的 TShark 解码。编译和仿真冒烟检查通过，**74 项自动化测试通过**。

### 5.2 实验 A：回退 N vs 选择重传

| 丢包率 | 模式 | 耗时(s) | 重传字节 | 重传比例 | 超时次数 | 快速重传 | 完整 |
|---|---|---|---|---|---|---|---|
| 0% | gobackn | 0.42 | 0 | 0.0% | 0 | 0 | 是 |
| 0% | selective | 0.42 | 0 | 0.0% | 0 | 0 | 是 |
| 2% | gobackn | 1.2 | 15018 | 2.9% | 1 | 8 | 是 |
| 2% | selective | 1.21 | 9216 | 1.8% | 1 | 7 | 是 |
| 5% | gobackn | 2.64 | 61098 | 11.7% | 7 | 23 | 是 |
| 5% | selective | 2.4783 | 33109 | 6.3% | 9 | 17 | 是 |
| 10% | gobackn | 4.2383 | 134485 | 25.7% | 24 | 28 | 是 |
| 10% | selective | 9.8367 | 74752 | 14.3% | 31 | 26 | 是 |

### 5.3 实验 B：固定窗口 vs AIMD

| 策略 | 耗时(s) | 吞吐(bps) | 重传字节 | 重传比例 | 最终 cwnd |
|---|---|---|---|---|---|
| fixed(8) | 1.9267 | 2176974 | 41642 | 7.9% | 8.0 |
| aimd | 2.4783 | 1692389 | 33109 | 6.3% | 7.49 |

### 5.4 实验 C：回环 socket 上的 RUDP vs TCP

| 协议 | 耗时(s) | 吞吐(Mbps) |
|---|---|---|
| TCP | 0.0009 | 9216.23 |
| RUDP | 0.0397 | 211.37 |

RUDP/TCP 耗时比：43.6×（1.0 MB 数据量）

A 中，10% 丢包时选择性重传将重传率从 25.7% 降至 14.3%，耗时从 4.2383 s 增至 9.8367 s。重传字节数和等待重传所花的时间分别体现不同成本。

![A：重传策略](images/05-2-retransmit-ratio.png)

B 中，AIMD 的重传率从 7.9% 降至 6.3%，吞吐也降低。仿真只有随机丢包，没有瓶颈队列。该条件下缩窗降低发送量，无法评价真实排队下的收益。

![B：拥塞窗口](images/05-1-cwnd-curve.png)

![B：固定窗口与 AIMD](images/05-3-fixed-vs-aimd.png)

C 的本机回环耗时比为 43.6×。这个结果反映当前用户态 Python 实现与内核 TCP 的差异，解释器、逐包调用和线程调度都会影响该比值。

![C：本机回环吞吐](images/05-5-tcp-vs-rudp.png)

### 5.5 实验 D：真实 UDP 弱网

512 KiB 文件，随机种子 7，配置额外单向时延为 0 ms，UDP 中继分别施加三档丢包。

| 丢包率 | 耗时 (秒) | 吞吐 (Mbps) | SHA-256 |
|---|---:|---:|---|
| 0% | 0.250 | 16.78 | 通过 |
| 5% | 19.875 | 0.21 | 通过 |
| 10% | 149.328 | 0.03 | 通过 |

三档均完整交付。10% 时耗时明显升高。D 记录端到端结果，具体重传触发由 E 的受控实验验证。

![D：本机弱网实测](images/05-4-e2e-lossy.png)

### 5.6 实验 E：包级证据

本机服务端分别使用 UDP 9000、9001 和 9002。中继每次只丢弃指定 DATA 的第一次发送，三次下载的 SHA-256 均通过。

| 现象 | 验证 |
|---|---|
| 握手 | 第 1、2、3 帧依次为 SYN、SYNACK、ACK。 |
| 快速重传 | 第 26 帧为原始 DATA Seq=12，第 41、42、45 帧均停在 ACK=12。第 46 帧重发同一序号。 |
| SACK | 第 45 帧在 ACK=12 的同时报告 SACK [13,16)，表示已收到 13、14、15。 |
| 超时重传 | 第 6 和 7 帧为同一 Seq=0，间隔约 62.0 ms。发送端日志确认触发时 RTO 为 50 ms。 |

![握手报文摘录](images/03-1-header-hex-frames.png)

![快速重传报文摘录](images/05-E-fast-retransmit-frames.png)

![选择性确认报文摘录](images/05-E-sack-frames.png)

![超时重传报文摘录](images/05-E-timeout-frames.png)

这些图来自原始 PCAPNG 中的真实字段和十六进制字节。Wireshark 界面的截图未保存。可以在 Wireshark 中打开 [证据目录](evidence/README.md) 所列的 PCAPNG，并按帧号核对。

### 5.7 实验 F：100 MiB 断点续传

首次下载到 8 MiB 时终止客户端。中断后，`big.bin.part` 大小为 **8,388,608 字节**，元数据仍在。重启串行服务端后，保留下载目录并执行同一客户端命令。服务端收到 `RESUME big.bin 8388608`，实际发送 **96,468,992 字节**。完成后正式文件为 **104,857,600 字节**，两个临时文件已清理。

源文件和下载件 SHA-256 均为 `0bd72ef6e84eb80269755781ab2a979627adfdc958936efe047166bb4cefd33a`。

第 4 帧的实际负载包含 RESUME big.bin 8388608。 RUDP 序号在新会话内独立计数，应用层偏移和剩余字节数用于证明续传。 [续传原始日志](evidence/F-resume.log)

![F：续传请求报文](images/05-F-resume-frames.png)

## 6. 问题、定位与处理

- README 的下载参数与当前代码不一致。以客户端参数定义为准，使用 `--name` 与 `--dest`。
- 中断后的连接可能继续占用串行服务端。F 在保留客户端部分文件的条件下重启服务端，验证续传由持久化文件状态驱动。
- Npcap 安装报错 `0x800700b7`。改用 Windows IPv4 原始套接字捕获本机的真实 UDP，再用 TShark 筛选并导出 PCAPNG。

## 7. 局限与改进方向

当前服务端串行处理，后续可增加按端点解复用。仿真器可加入带宽瓶颈与队列，进一步评估 AIMD。C 是单机单次基准，若要比较其他环境，应增加重复次数和网络条件。当前范围包括可靠传输和分发，扩展项包括加密、并发分发和跨公网使用。

## 8. 实际分工

| 姓名 / 学号 | 负责模块 | 具体产出 |
|---|---|---|
| 刘子杨（组长） | 传输层 | `rudp/packet.py`、`sender.py`、`receiver.py`；序号/确认/SACK/窗口/重传与对应单测 |
| 纪景瑞 | 拥塞与仿真 | `rudp/congestion.py`、`link.py`、`apps/bench.py`；cwnd 曲线与实验 A/B/C 数据 |
| 黎博文 | 应用层与验证 | `apps/server.py`、`client.py`、`fileproto.py`、`scripts/e2e_lossy.py`；断点续传、SHA-256 校验与实验 D |

## 附录：运行与复现

在仓库根目录执行。实验 E/F 的受控丢包、抓包、续传和帧索引见 [证据目录](evidence/README.md)。

```powershell
python -m pip install -r scripts/requirements.txt
python -m scripts.run_checks
python -m apps.bench --only a,b,c --payload 524288
python -m scripts.e2e_lossy --losses 0 0.05 0.10 --size 524288
```

- [A/B/C 基准 JSON](../results/benchmark.json) · [基准表](../results/benchmark.md)
- [D 弱网日志](evidence/D-e2e-lossy.log) · [自检日志](evidence/self-check.log)
- [E/F 帧索引](evidence/E-F-frames.json) · [F 校验记录](evidence/F-resume.json)
