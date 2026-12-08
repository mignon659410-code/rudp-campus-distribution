# 基于 UDP 的自定义可靠传输协议与校园机房大文件分发系统

> 计算机网络实验 · [第 X 组]
> 在 UDP 之上**自己实现**可靠传输（滑动窗口 + SACK + 快速重传 + RTT 估计 + 拥塞控制），
> 再用它做机房镜像/课件的大文件分发，并给出可复现的对照实验数据。

<p align="left">
  <em>纯标准库实现，无第三方运行时依赖；测试用 pytest。</em>
</p>

---

## 这是什么

TCP 已经在操作系统里了，为什么还要自己写？因为**这道题要考的是"传输层怎么造"，不是"怎么用"**。
现成协议栈（HTTP / FTP / WebRTC）只能证明你会调库；本题要求你能解释并实现：

| 能力 | 本项目对应实现 | 可验证的证据 |
| --- | --- | --- |
| 报文编解码与完整性校验 | `rudp/packet.py`（16 字节头 + CRC32） | `tests/test_packet.py`、抓包图 |
| 滑动窗口与按序交付 | `rudp/sender.py` / `rudp/receiver.py` | 实验 A 的重传字节数 |
| 选择性确认（SACK） | ACK 负载携带区间列表 | 实验 A `selective` vs `gobackn` |
| 超时重传与 RTT 估计 | Jacobson/Karels 平滑 + 退避 | 实验 B/D 的耗时 |
| 拥塞控制 | 慢启动 / 拥塞避免 / 快速恢复 | 实验 B 的 `cwnd_trace` |
| 大文件分块与校验 | `apps/server.py` / `apps/client.py` | SHA-256 全量比对 |
| 断点续传 | `.part` + `.part.json` + `RESUME` | 实验 F 的日志 |

**明确不做**（写进报告第 7 章）：加密、NAT 穿透、跨公网组网、多客户端并发。

---

## 三分钟跑起来

```bash
# 0) 环境：Python 3.10+（仅测试需要 pytest）
python -m pip install -r scripts/requirements.txt

# 1) 一键自检：编译 + 单元测试 + 仿真冒烟
python -m scripts.run_checks

# 2) 对照实验（A 回退N/选择重传、B 固定窗口/AIMD、C 对比 TCP）
python -m apps.bench --only a,b,c --payload 524288

# 3) 真实 socket 弱网端到端（自研丢包中继，逐条校验 SHA-256）
python -m scripts.e2e_lossy --losses 0 0.05 0.10 --size 524288

# 4) 手工玩一把分发
python -m scripts.make_demo_file --size 8388608 --name big.bin --dir shared
python -m apps.server --shared shared --port 9000              # 终端 A
python -m apps.client --port 9000 --name big.bin --dest downloads   # 终端 B

# 5) 重绘报告图表（Pillow 手绘，不需要 matplotlib）
python -m scripts.make_figures
```

中断第 4 步的下载再重跑同一条命令，会从 `.part` 的断点继续 —— 日志里能看到 `RESUME`。

---

## 关键数据（`results/benchmark.json`，payload 512 KB，delay 10 ms）

**实验 A：回退 N vs 选择性重传**（3 个随机种子平均）

| 丢包率 | 回退 N 耗时 | 回退 N 重传率 | 选择性重传耗时 | 选择性重传率 |
| --- | --- | --- | --- | --- |
| 0% | 0.42 s | 0.0% | 0.42 s | 0.0% |
| 2% | 1.20 s | 2.9% | 1.21 s | 1.8% |
| 5% | 2.64 s | 11.7% | 2.48 s | 6.3% |
| 10% | **4.24 s** | 25.7% | 9.84 s | **14.3%** |

结论：选择性重传省字节（14.3% vs 25.7%），但 **10% 丢包下反而更慢** —— 单缺口补发在连续丢包时更依赖 RTO 等待。这条反直觉结果是本项目最值得讲的一点。

**实验 B：固定窗口 vs AIMD**（5% 丢包）

| 变体 | 耗时 | 吞吐 | 重传率 | 最终 cwnd |
| --- | --- | --- | --- | --- |
| 固定窗口 8 | 1.93 s | 2.18 Mbps | 7.9% | 8.0 |
| AIMD | 2.48 s | 1.69 Mbps | 6.3% | 7.49 |

结论：AIMD 少传了数据（重传率更低），但**在随机丢包下更慢**。原因是仿真器没有排队模型，砍窗只有代价没有收益 —— 报告里如实写出，并给出"加瓶颈队列"的改进方向。

**实验 C：RUDP vs TCP（本机回环，1 MB）**

| 实现 | 耗时 | 吞吐 | 相对耗时 |
| --- | --- | --- | --- |
| TCP（内核） | 0.9 ms | 9,216 Mbps | 1× |
| 本项目 RUDP | 39.7 ms | 211.4 Mbps | **43.6×** |

差距来自用户态与逐包系统调用，不是协议设计 —— 见 `docs/07` 的归因分解。

**实验 D：弱网端到端**（`scripts/e2e_lossy.py`，512 KB，单向时延 0 ms，全部 SHA-256 校验通过）

| 丢包率 | 耗时 | 吞吐 | 结果 |
| --- | --- | --- | --- |
| 0% | 0.250 s | 16.78 Mbps | 通过 |
| 5% | 19.875 s | 0.21 Mbps | 通过 |
| 10% | 149.328 s | 0.03 Mbps | 通过 |

三条链路全部 SHA-256 校验通过。10% 下的慢由 RTO 等待主导（约 44 次丢失），
不是窗口或协议缺陷 —— 归因见 `docs/07-弱网测试与性能分析.md`。

---

## 项目结构

```
rudp-campus-distribution/
├── rudp/                  # 传输层（不依赖任何业务代码）
│   ├── packet.py          #   16 字节头、CRC32、SACK 编解码
│   ├── protocol.py        #   MSS/窗口/RTO 等常量
│   ├── sender.py          #   发送端：窗口、SACK 处理、快速重传、RTO
│   ├── receiver.py        #   接收端：乱序缓冲、按序交付、累积+SACK
│   ├── congestion.py      #   慢启动/拥塞避免/快速恢复；FixedWindow 对照
│   ├── link.py            #   单线程事件驱动的丢包仿真器
│   └── connection.py      #   socket 封装：阻塞 + 事件双 API
├── apps/                  # 应用层
│   ├── fileproto.py       #   控制行协议、SHA-256、分块
│   ├── server.py          #   分发服务端（LIST/GET/RESUME/QUIT）
│   ├── client.py          #   客户端（断点续传、校验）
│   ├── bench.py           #   实验 A/B/C，输出 results/
│   └── lossy_proxy.py     #   真实 socket 上的丢包/时延中继
├── scripts/
│   ├── e2e_lossy.py       #   弱网端到端验证（输出 Markdown 表）
│   ├── run_checks.py      #   一键自检，CI 也用它
│   ├── make_figures.py    #   用 Pillow 手绘报告图表
│   ├── make_slides.py     #   生成答辩 PPT（Pillow + python-pptx）
│   └── make_demo_file.py  #   造随机大文件
├── tests/                 # 74 个用例，覆盖编解码/窗口/拥塞/仿真/端到端
├── docs/                  # 00–09 实验全过程文档（见下）
├── report/                # 提交版报告、汇报 PPT、图表与原始证据（pcapng/日志/抓包脚本）
├── results/               # 基准数据（JSON + Markdown）
├── ci/                    # 待启用的工作流（启用方法见 ci/README.md）
└── PROTOCOL.md            # 协议规范（权威说明）
```

---

## 文档索引

| 文档 | 内容 |
| --- | --- |
| [PROTOCOL.md](PROTOCOL.md) | 报文格式、状态机、SACK 语义、默认参数 |
| [docs/00-总览与分工.md](docs/00-总览与分工.md) | 三个里程碑、角色分工、验收清单 |
| [docs/01-选题背景与需求分析.md](docs/01-选题背景与需求分析.md) | 为什么这道题不是调库、需求 F1–F6 |
| [docs/02-协议设计.md](docs/02-协议设计.md) | 每个设计选择的理由与取舍 |
| [docs/03-可靠传输机制详解.md](docs/03-可靠传输机制详解.md) | 窗口 / SACK / RTO / 快速恢复，每节给代码位置 |
| [docs/04-应用层设计.md](docs/04-应用层设计.md) | 分块、校验、断点续传、多客户端与限速设计 |
| [docs/05-实现结构与代码导览.md](docs/05-实现结构与代码导览.md) | 模块 API 表、一次 GET 的调用链 |
| [docs/06-实验与验证方法.md](docs/06-实验与验证方法.md) | 实验矩阵 A–F、抓包过滤器、复现命令 |
| [docs/07-弱网测试与性能分析.md](docs/07-弱网测试与性能分析.md) | 吞吐修复全过程与归因 |
| [docs/08-答辩要点与分工.md](docs/08-答辩要点与分工.md) | 可能被问到的 20 个问题与答法 |
| [docs/09-交接说明.md](docs/09-交接说明.md) | 换人接手时先读：现状、复现命令、未完成项、踩过的坑 |
| [docs/10-实验分析报告.md](docs/10-实验分析报告.md) | 组内科普：系统拆解、六个实验、30 个问答、常见误解 |
| [docs/11-答辩演示手册.md](docs/11-答辩演示手册.md) | 现场演示脚本：D1–D4 命令、预期输出、代码走读、事故预案 |
| [report/RUDP 实验报告.md](<report/RUDP 实验报告.md>) | 提交版报告：8 章 + 附录复现命令 |
| [report/汇报演示.pptx](report/汇报演示.pptx) | 16 页答辩用 PPT（每页带演讲备注） |
| [report/汇报讲稿.md](report/汇报讲稿.md) | 逐页口播稿：每页目标、讲法、过渡句、被打断怎么答 |
| [report/evidence/README.md](report/evidence/README.md) | 4 个 pcapng 的抓法、帧号与结论 |
| [report/实验报告模板.md](report/实验报告模板.md) | 空模板，换题目时复制它重写 |

---

## 设计取舍（面试/答辩高频）

1. **SACK 放在 ACK 的 payload 里**：DATA 头保持 16 字节最紧，且不需要改报文格式。
2. **按段控窗而非按字节**：实现简单、与 MSS 对齐；代价是高 BDP 链路上粒度粗。
3. **服务端串行处理单客户端**：UDP 单 socket 并发收发会串包，正确性优先；多客户端方案写在 `docs/04`。
4. **仿真是单线程事件循环**：无线程 ⇒ 结果可复现（固定 seed），也便于画 cwnd 曲线。
5. **同一次丢失事件只快速重传一次**：反复触发会把 cwnd 反复减半（实测掉到 3），已用 `_fast_retx_base` 拦住。

---

## 已知局限

- 单客户端串行；无并发限速实现（只有设计）。
- 仿真器只有随机丢包，无排队/瓶颈链路，因此 AIMD 的优势体现不出来。
- 逐包 `recvfrom` + `settimeout` 的 Python 实现吞吐上限约 2 MB/s。
- 10% 丢包下吞吐由 RTO 等待主导，抖动大。

---

## 分工

| 成员 | 角色 | 模块 | 主要文件 |
| --- | --- | --- | --- |
| 刘子杨 | 组长 | 传输层 | `rudp/packet.py`、`rudp/sender.py`、`rudp/receiver.py` |
| 纪景瑞 | 组员 | 拥塞与仿真 | `rudp/congestion.py`、`rudp/link.py`、`apps/bench.py` |
| 黎博文 | 组员 | 应用层与验证 | `apps/server.py`、`apps/client.py`、`scripts/e2e_lossy.py` |

## 许可证

[MIT](LICENSE) © 2026 mignon659410-code
