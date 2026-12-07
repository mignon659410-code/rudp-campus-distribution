# report/：报告与证据目录

本目录存放**提交用的报告**及其素材。

```
report/
├── RUDP 实验报告.md     # 提交版报告（正文 + 附录复现命令）
├── 实验报告模板.md      # 空模板，换题目时复制它重写
├── images/              # 报告里插入的图
└── evidence/            # 原始证据（.pcapng、日志、帧索引、抓包脚本、Lua 解析器）
```

## 图片

| 文件名 | 内容 | 来源 |
| --- | --- | --- |
| `images/02-1-packet-format.png` | 16 字节头逐字段图 | `python -m scripts.make_figures` |
| `images/05-1-cwnd-curve.png` | AIMD 与固定窗口的 cwnd 轨迹 | 同上，取 `results/benchmark.json` 的 `cwnd_trace` |
| `images/05-2-retransmit-ratio.png` | 回退 N vs 选择重传：重传比例与耗时 | 同上，取实验 A |
| `images/05-3-fixed-vs-aimd.png` | 固定窗口 vs AIMD 的吞吐对比 | 同上，取实验 B |
| `images/05-4-e2e-lossy.png` | 真实 socket 弱网端到端耗时 | 同上，`E2E` 常量与 `evidence/D-e2e-lossy.log` 同源 |
| `images/05-5-tcp-vs-rudp.png` | 回环 socket 上 RUDP 与 TCP 的吞吐 | 同上，取实验 C |
| `images/03-1-header-hex-frames.png` | 握手三帧的字段与十六进制摘录 | `evidence/E-handshake.pcapng` 第 1–3 帧 |
| `images/05-E-fast-retransmit-frames.png` | 重复 ACK 与快速重传的帧序列 | `evidence/E-fast-retransmit.pcapng` 第 26/41/42/45/46 帧 |
| `images/05-E-sack-frames.png` | SACK `[13,16)` 的报文证据 | 同上第 41/42/45 帧 |
| `images/05-E-timeout-frames.png` | Seq=0 的超时重传（间隔 62 ms） | `evidence/E-timeout.pcapng` 第 6/7 帧 |
| `images/05-F-resume-frames.png` | `RESUME big.bin 8388608` 在报文中 | `evidence/F-resume.pcapng` 第 4 帧 |

前六张由 `python -m scripts.make_figures` 一键重绘（Pillow 手绘，不依赖 matplotlib）；
后五张是从 pcapng 里按帧号摘出来的字段图，帧号对应关系记在 `evidence/E-F-frames.json`。

## 证据

| 文件 | 内容 |
| --- | --- |
| `evidence/E-handshake.pcapng` | UDP 9000，三次握手 |
| `evidence/E-fast-retransmit.pcapng` | UDP 9001，Seq=12、三个重复 ACK、SACK `[13,16)`、第 46 帧重发 |
| `evidence/E-timeout.pcapng` | UDP 9002，Seq=0 超时重传，间隔约 62 ms |
| `evidence/F-resume.pcapng` | UDP 9003，续传会话开头与 `RESUME` 请求 |
| `evidence/E-F-frames.json` | 每张图对应的 pcapng、帧号与结论 |
| `evidence/E-events.json` | 定点丢包注入、发送端判定、SHA-256 |
| `evidence/F-resume.log` / `F-resume.json` | `.part` 长度、应用偏移、实际发送字节、SHA-256 |
| `evidence/self-check.log` | 编译 + 74 个单测 + 冒烟的自检输出 |
| `evidence/ABC-benchmark.log` | 实验 A/B/C 的原始控制台输出 |
| `evidence/D-e2e-lossy.log` | 实验 D 的三条链路日志与汇总表 |
| `evidence/course-rudp.lua` | Wireshark Lua 解析器，把 RUDP 头展开成字段 |
| `evidence/capture_loopback.py` | 用 Windows 原始套接字抓回环 IPv4（Npcap 装不上时的替代方案） |
| `evidence/reproduce-e-f.py` | 一键复现 E/F 的证据采集 |

打开 pcapng 并加载解析器：

```powershell
& 'C:\Program Files\Wireshark\Wireshark.exe' -r .\E-fast-retransmit.pcapng `
    -X lua_script:course-rudp.lua -Y 'udp.port == 9001'
```

## 三条硬要求

1. **抓包必须真抓**：报告里贴的十六进制要与 `PROTOCOL.md` 的字段表逐字节对上，且能在 pcapng 里按帧号复核。
2. **数字必须来自仓库里的脚本**：报告里每个耗时/吞吐都应能在 `results/benchmark.json`、`results/benchmark.md` 或 `evidence/*.log` 里找到同源记录。
3. **图不能只有截图**：每张图下面写 2–3 行"这张图说明了什么"，否则评分表里"验证"一项按半分计。
