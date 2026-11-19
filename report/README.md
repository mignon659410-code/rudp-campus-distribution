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
| `images/03-1-header-hex.png` | 16 字节头在 Wireshark 里的十六进制视图 | 实验 E 抓包 |
| `images/03-2-state-machine.png` | 连接状态机 | 手绘 / mermaid 导出 |
| `images/05-1-cwnd-curve.png` | AIMD 的 cwnd 随时间变化 | `results/benchmark.json` 的 `cwnd_trace` 绘制 |
| `images/05-2-retx-compare.png` | 两种重传策略的重传率柱状图 | `results/benchmark.md` 表 A |
| `images/05-3-e2e-table.png` | 弱网端到端统计 | `scripts/e2e_lossy.py` 输出 |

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
