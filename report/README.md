# report/：报告与证据目录

本目录存放**提交用的报告**及其素材。

```
report/
├── 实验报告模板.md      # 报告骨架，复制成 report/实验报告-<组长>.md 再填
├── images/              # 报告里插入的图（拓扑、时序图、cwnd 曲线、抓包截图）
└── evidence/            # 原始证据（.pcapng 抓包、终端日志、校验输出）
```

## 图片命名约定

`images/<编号>-<内容>.png`，编号与报告章节对应，便于交叉引用：

| 文件名 | 内容 | 来源 |
| --- | --- | --- |
| `images/02-1-packet-format.png` | 16 字节头逐字段图 | `python -m scripts.make_figures` 生成 |
| `images/05-1-cwnd-curve.png` | AIMD 与固定窗口的 cwnd 轨迹 | 同上，数据取 `results/benchmark.json` 的 `cwnd_trace` |
| `images/05-2-retransmit-ratio.png` | 回退 N vs 选择重传：重传比例与耗时 | 同上，数据取实验 A |
| `images/05-3-fixed-vs-aimd.png` | 固定窗口 vs AIMD 的吞吐对比 | 同上，数据取实验 B |
| `images/05-4-e2e-lossy.png` | 真实 socket 弱网端到端耗时 | `scripts/e2e_lossy.py` 的输出（脚本内 `E2E` 常量，与 docs/07 表 2 同源） |
| `images/05-5-tcp-vs-rudp.png` | 回环 socket 上 RUDP 与 TCP 的吞吐 | 同上，数据取实验 C |
| `images/03-1-header-hex.png` | 16 字节头在 Wireshark 里的十六进制视图 | **待补**：实验 E 真抓包后自己截 |

前六张图由 `python -m scripts.make_figures` 一键重绘（Pillow 手绘，不依赖 matplotlib），数据变了重跑一次即可，不要手工改图。

## 证据命名约定

`evidence/<实验编号>-<内容>.<扩展名>`：

| 文件名 | 内容 |
| --- | --- |
| `evidence/E-handshake.pcapng` | 三次握手抓包 |
| `evidence/E-retransmit.pcapng` | 快速重传与超时重传抓包 |
| `evidence/F-resume.log` | 断点续传的客户端/服务端日志 |

## 三条硬要求

1. **抓包必须真抓**：Wireshark 过滤器用 `udp.port == 9000`，报告里贴的十六进制要与 `PROTOCOL.md` 的字段表逐字节对上。
2. **数字必须来自仓库里的脚本**：报告里每个耗时/吞吐都应能在 `results/benchmark.json` 或 `scripts/e2e_lossy.py` 的输出里找到同源数据。
3. **图不能只有截图**：每张图下面写 2–3 行"这张图说明了什么"，否则评分表里"验证"一项按半分计。
