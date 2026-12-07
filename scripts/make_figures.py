#!/usr/bin/env python3
"""用 Pillow 手绘实验报告需要的图表，不依赖 matplotlib。

matplotlib 在部分机房/CI 环境里不可用（本机就没有），所以这里直接用
Pillow 画：坐标轴、网格、刻度、图例、标注全部自己算。Pillow 是 pytest
环境的既有依赖之外唯一需要的东西（本机自带）。

输出（默认写入 report/images/）：

    02-1-packet-format.png    RUDP 报文格式（16 字节头 + SACK + CRC32）
    05-1-cwnd-curve.png       实验 B：AIMD vs 固定窗口的 cwnd 轨迹
    05-2-retransmit-ratio.png 实验 A：回退 N vs 选择重传的重传比例与耗时
    05-3-fixed-vs-aimd.png    实验 B：吞吐量与重传比例
    05-4-e2e-lossy.png        真实 socket + 丢包代理：端到端耗时
    05-5-tcp-vs-rudp.png      实验 C：回环 socket 上 RUDP 与 TCP 的吞吐

用法：

    python -m scripts.make_figures
    python -m scripts.make_figures --out 某个目录
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "results" / "benchmark.json"
DEFAULT_OUT = ROOT / "report" / "images"

# 真实 socket + 丢包代理的端到端结果，来源：scripts/e2e_lossy.py 在
# 2026-12-07 的运行（512 KB，单向时延 0 ms，seed 7），与报告 5.5 节、
# report/evidence/D-e2e-lossy.log 同源。
E2E = [
    (0.0, 0.250, 16.78),
    (0.05, 19.875, 0.21),
    (0.10, 149.328, 0.03),
]

# ---------------------------------------------------------------- 配色与字体

INK = (32, 32, 32)
SUB = (110, 110, 110)
GRID = (228, 228, 228)
AXIS = (90, 90, 90)
BLUE = (31, 119, 180)
RED = (214, 39, 40)
GREEN = (44, 160, 44)
ORANGE = (255, 127, 14)
FILL_AI = (219, 234, 244)
FILL_ACC = (235, 235, 235)

_FONT_PATHS = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
_FONT_BOLD = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]
_cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _cache:
        return _cache[key]
    paths = (_FONT_BOLD + _FONT_PATHS) if bold else _FONT_PATHS
    for path in paths:
        if Path(path).exists():
            try:
                f = ImageFont.truetype(path, size)
                _cache[key] = f
                return f
            except OSError:
                continue
    try:
        f = ImageFont.truetype("arial.ttf", size)
    except OSError:
        f = ImageFont.load_default()
    _cache[key] = f
    return f


def tw(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont) -> int:
    left, _, right, _ = draw.textbbox((0, 0), text, font=f)
    return right - left


def center(draw, xy, text, f, fill=INK):
    w = tw(draw, text, f)
    draw.text((xy[0] - w / 2, xy[1] - 11), text, font=f, fill=fill)


def fmt_num(v: float) -> str:
    if v >= 1000:
        return f"{v:,.0f}"
    if v >= 100:
        return f"{v:.0f}"
    if v >= 10:
        return f"{v:.1f}"
    if v >= 1:
        return f"{v:.2f}"
    return f"{v:.3f}"


def fmt_ratio(v: float) -> str:
    return f"{v * 100:.0f}%"


def nice_max(value: float) -> float:
    """把上界抬到 1/1.2/2/2.5/3/4/5/6/8 乘以 10 的幂，让刻度读起来整齐。"""
    if value <= 0:
        return 1.0
    exp = 10 ** math.floor(math.log10(value))
    for mult in (1, 1.2, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if mult * exp >= value:
            return mult * exp
    return 10 * exp


def canvas(width: int, height: int, title: str, subtitle: str = ""):
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    draw.text((52, 30), title, font=font(30, True), fill=INK)
    if subtitle:
        draw.text((52, 72), subtitle, font=font(18), fill=SUB)
    return img, draw


def frame(draw, box, ymin: float, ymax: float, ylabel: str, fmt=fmt_num, ticks=5):
    """画坐标轴与水平网格，返回 (x0, y0, x1, y1) 与 value->y 的映射。"""
    x0, y0, x1, y1 = box
    if ylabel:
        draw.text((x0, y0 - 34), ylabel, font=font(17), fill=SUB)
    for i in range(ticks + 1):
        frac = i / ticks
        y = y1 - frac * (y1 - y0)
        draw.line([(x0, y), (x1, y)], fill=GRID, width=1)
        label = fmt(ymin + frac * (ymax - ymin))
        draw.text((x0 - 12 - tw(draw, label, font(16)), y - 10), label, font=font(16), fill=SUB)
    draw.line([(x0, y0), (x0, y1)], fill=AXIS, width=2)
    draw.line([(x0, y1), (x1, y1)], fill=AXIS, width=2)

    def to_y(v: float) -> float:
        return y1 - (v - ymin) / (ymax - ymin) * (y1 - y0)

    return (x0, y0, x1, y1), to_y


def legend(draw, x, y, items, f=None):
    """在 (x, y) 处画一行图例；items = [(label, color, filled)]。"""
    f = f or font(17)
    for label, color, filled in items:
        if filled:
            draw.rectangle([x, y + 4, x + 26, y + 18], fill=color)
        else:
            draw.line([(x, y + 11), (x + 26, y + 11)], fill=color, width=4)
        draw.text((x + 34, y), label, font=f, fill=INK)
        x += 44 + tw(draw, label, f)


# ------------------------------------------------------------------ 图 1 报文


def fig_packet_format(path: Path) -> None:
    cells = [
        ("Magic", 2, BLUE),
        ("Ver", 1, GREEN),
        ("Type", 1, GREEN),
        ("Seq（4 字节）", 4, BLUE),
        ("Ack（4 字节）", 4, BLUE),
        ("Window", 2, ORANGE),
        ("Length", 2, ORANGE),
    ]
    img, d = canvas(
        1280,
        520,
        "RUDP 报文格式：16 字节固定头 + 4 字节 CRC32 + 载荷",
        "SACK 信息放进 ACK 的载荷里，DATA 头保持最紧凑（见 PROTOCOL.md）",
    )
    unit = 62
    x0, y = 88, 180
    offset = 0
    for name, size, color in cells:
        width = unit * size
        d.rectangle([x0, y, x0 + width, y + 92], fill=color, outline=(255, 255, 255), width=2)
        d.text((x0 + 10, y + 12), name, font=font(17), fill="white")
        d.text((x0 + 10, y + 62), f"{offset}–{offset + size - 1}", font=font(15), fill="white")
        offset += size
        x0 += width
    # CRC 与载荷
    x0, y2 = 88, y + 108
    d.rectangle([x0, y2, x0 + unit * 4, y2 + 76], fill=RED)
    d.text((x0 + 10, y2 + 10), "CRC32（4 字节）", font=font(16), fill="white")
    d.text((x0 + 10, y2 + 42), "校验范围：头部 + 载荷", font=font(14), fill="white")
    d.rectangle([x0 + unit * 4, y2, 1192, y2 + 76], fill=FILL_ACC, outline=AXIS, width=2)
    d.text((x0 + unit * 4 + 16, y2 + 26), "payload（DATA ≤ 1200 字节；ACK 时放 SACK 块）", font=font(17), fill=INK)

    # 字节标尺
    ruler_y = 400
    d.text((88, ruler_y - 26), "字节偏移", font=font(16), fill=SUB)
    for i in range(0, 17):
        x = 88 + unit * i
        d.line([(x, ruler_y), (x, ruler_y + 12)], fill=AXIS, width=1)
        if i % 2 == 0:
            d.text((x - 4, ruler_y + 16), str(i), font=font(15), fill=SUB)

    d.text((88, 452), "类型：1=DATA  2=ACK  3=SYN  4=SYNACK  5=FIN  6=FINACK", font=font(17), fill=INK)
    img.save(path)


# -------------------------------------------------------------- 图 2 cwnd 曲线


def fig_cwnd(path: Path, bench: dict) -> None:
    rows = {row["variant"]: row for row in bench.get("b", [])}
    if "aimd" not in rows:
        print("[figures] 跳过 cwnd 曲线：benchmark.json 缺实验 B 的 cwnd_trace")
        return
    img, d = canvas(
        1280,
        780,
        "实验 B：AIMD 与固定窗口的拥塞窗口轨迹（丢包 5%）",
        "横轴为传输耗时，纵轴为 cwnd（包）。固定窗口恒为 8；AIMD 在丢包后回落，再线性增长",
    )
    box = (110, 150, 1210, 600)
    max_t = max(
        (p[0] for row in rows.values() for p in row.get("cwnd_trace", [])), default=1.0
    )
    ymax = max(
        (p[1] for row in rows.values() for p in row.get("cwnd_trace", [])), default=10.0
    )
    ymax = nice_max(ymax * 1.05)
    (x0, y0, x1, y1), to_y = frame(d, box, 0, ymax, "cwnd（包）")

    for i in range(5):
        t = max_t * i / 4
        x = x0 + (t / max_t) * (x1 - x0)
        d.line([(x, y1), (x, y1 + 8)], fill=AXIS, width=1)
        center(d, (x, y1 + 24), f"{t:.2f}s", font(15), SUB)
    center(d, ((x0 + x1) / 2, y1 + 52), "时间", font(17), SUB)

    for label, color in (("aimd", BLUE), ("fixed(8)", GREEN)):
        trace = rows[label].get("cwnd_trace", [])
        if not trace:
            continue
        pts = [(x0 + (t / max_t) * (x1 - x0), to_y(c)) for t, c in trace]
        if label == "fixed(8)":
            d.line(pts, fill=color, width=3)
        else:
            d.line(pts, fill=color, width=2)
        if len(pts) > 260:
            pts = pts[:: max(1, len(pts) // 260)]
            pts.append((x0 + (trace[-1][0] / max_t) * (x1 - x0), to_y(trace[-1][1])))
        for px, py in pts:
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=color)

    legend(d, 130, 676, [("AIMD（拥塞控制）", BLUE, False), ("固定窗口 8", GREEN, False)])
    d.text(
        (130, 716),
        "随机丢包下 AIMD 只砍窗不加吞吐，这是必须写进报告的诚实结论",
        font=font(16),
        fill=SUB,
    )
    img.save(path)


# ------------------------------------------------------------ 图 3 重传率对比


def fig_retransmit(path: Path, bench: dict) -> None:
    rows = bench.get("a", [])
    if not rows:
        return
    img, d = canvas(
        1400,
        720,
        "实验 A：回退 N 与选择重传的重传代价（512 KB，3 个种子平均）",
        "左：重传字节占比；右：完成传输耗时。丢包越高，选择重传省字节但等超时更久",
    )
    losses = sorted({row["loss"] for row in rows})
    gbn = {row["loss"]: row for row in rows if row["mode"] == "gobackn"}
    sel = {row["loss"]: row for row in rows if row["mode"] == "selective"}

    # 左面板：重传比例
    box1 = (110, 170, 660, 600)
    peak_ratio = max(row["retransmit_ratio"] for row in rows)
    ratio_max = nice_max(peak_ratio * 1.15) if peak_ratio > 0 else 0.1
    (x0, y0, x1, y1), to_y = frame(d, box1, 0, ratio_max, "", fmt_ratio)
    d.text((110, 128), "重传比例", font=font(19, True), fill=INK)
    slot = (x1 - x0) / len(losses)
    bar_w = slot * 0.28
    for i, loss in enumerate(losses):
        cx = x0 + slot * (i + 0.5)
        for j, (src, color) in enumerate(((gbn, RED), (sel, BLUE))):
            value = src[loss]["retransmit_ratio"]
            bx = cx - bar_w - 4 + j * (bar_w + 8)
            top = to_y(value)
            d.rectangle([bx, top, bx + bar_w, y1], fill=color)
            center(d, (bx + bar_w / 2, top - 18), fmt_ratio(value), font(15), INK)
        center(d, (cx, y1 + 26), f"{loss:.0%}", font(17), INK)

    # 右面板：耗时
    box2 = (760, 170, 1310, 600)
    dur_max = nice_max(max(row["duration"] for row in rows) * 1.15)
    (x0, y0, x1, y1), to_y = frame(d, box2, 0, dur_max, "", fmt_num, ticks=4)
    d.text((760, 128), "完成耗时（秒）", font=font(19, True), fill=INK)
    slot = (x1 - x0) / len(losses)
    for i, loss in enumerate(losses):
        cx = x0 + slot * (i + 0.5)
        for j, (src, color) in enumerate(((gbn, RED), (sel, BLUE))):
            value = src[loss]["duration"]
            bx = cx - bar_w - 4 + j * (bar_w + 8)
            top = to_y(value)
            d.rectangle([bx, top, bx + bar_w, y1], fill=color)
            center(d, (bx + bar_w / 2, top - 18), f"{value:.2f}", font(15), INK)
        center(d, (cx, y1 + 26), f"{loss:.0%}", font(17), INK)

    legend(d, 110, 660, [("回退 N", RED, True), ("选择重传", BLUE, True)])
    img.save(path)


# ------------------------------------------------------- 图 4 固定窗口 vs AIMD


def fig_ab(path: Path, bench: dict) -> None:
    rows = bench.get("b", [])
    if not rows:
        return
    img, d = canvas(
        1280,
        680,
        "实验 B：固定窗口 8 与 AIMD 的吞吐对比（丢包 5%，512 KB）",
        "固定窗口吞吐更高、AIMD 重传更少 —— 在随机丢包模型下，拥塞控制没有收益只有代价",
    )
    box = (120, 170, 1180, 570)
    tput_max = nice_max(max(row["throughput_bps"] for row in rows) * 1.3)
    (x0, y0, x1, y1), to_y = frame(
        d, box, 0, tput_max, "吞吐（bps）", fmt=lambda v: f"{v / 1e6:.2f}M"
    )
    slot = (x1 - x0) / len(rows)
    for i, row in enumerate(rows):
        cx = x0 + slot * (i + 0.5)
        width = slot * 0.34
        top = to_y(row["throughput_bps"])
        color = GREEN if row["variant"].startswith("fixed") else BLUE
        d.rectangle([cx - width / 2, top, cx + width / 2, y1], fill=color)
        center(d, (cx, top - 22), f"{row['throughput_bps'] / 1e6:.2f} Mbps", font(18), INK)
        center(d, (cx, y1 + 30), row["variant"], font(18), INK)
        center(
            d,
            (cx, y1 + 58),
            f"重传 {row['retransmit_ratio']:.1%} · {row['duration']:.2f}s",
            font(15),
            SUB,
        )
    img.save(path)


# ------------------------------------------------------------ 图 5 端到端耗时


def fig_e2e(path: Path) -> None:
    img, d = canvas(
        1280,
        620,
        "真实 socket + 丢包代理：512 KB 文件端到端耗时（对数刻度）",
        "数据来源 scripts/e2e_lossy.py（2026-12-07，单向时延 0 ms，seed 7）；三次传输 SHA-256 全部一致",
    )
    x0, x1 = 200, 1080
    y0, y1 = 180, 540
    lo, hi = -1.0, 2.5  # log10 秒
    d.text((x0, y0 - 34), "耗时（秒，对数刻度）", font=font(17), fill=SUB)

    def to_x(seconds: float) -> float:
        v = math.log10(max(seconds, 10 ** lo))
        return x0 + (v - lo) / (hi - lo) * (x1 - x0)

    for exp in range(-1, 3):
        v = 10 ** exp
        x = to_x(v)
        d.line([(x, y0), (x, y1)], fill=GRID, width=1)
        center(d, (x, y1 + 24), f"{v:g}s", font(15), SUB)
    d.line([(x0, y1), (x1, y1)], fill=AXIS, width=2)

    for i, (loss, seconds, mbps) in enumerate(E2E):
        cy = y0 + (y1 - y0) * (i + 0.5) / len(E2E)
        d.text((70, cy - 10), f"丢包 {loss:.0%}", font=font(19), fill=INK)
        d.rectangle([x0, cy - 24, to_x(seconds), cy + 24], fill=BLUE if i != 2 else RED)
        d.text(
            (to_x(seconds) + 12, cy - 12),
            f"{seconds:.3f}s · {mbps:.2f} Mbps",
            font=font(17),
            fill=INK,
        )
    d.text(
        (200, 585),
        "10% 丢包时约 44 次丢失的 RTO 等待主导了耗时，抖动来自线程调度与轮询颗粒度（见 docs/07 §6）",
        font=font(16),
        fill=SUB,
    )
    img.save(path)


# --------------------------------------------------------- 图 6 TCP 与 RUDP


def fig_tcp(path: Path, bench: dict) -> None:
    c = bench.get("c")
    if not c:
        return
    img, d = canvas(
        1280,
        620,
        "实验 C：回环 socket 上 RUDP 与 TCP 的吞吐（1 MB）",
        f"耗时比 {c['rudp_overhead']}×：差距来自 Python 用户态逐包处理，而非协议设计",
    )
    box = (180, 200, 1140, 520)
    hi = math.log10(max(c["tcp_mbps"], c["rudp_mbps"]) * 2)
    lo = 1.0

    def to_y(v: float) -> float:
        return box[3] - (math.log10(v) - lo) / (hi - lo) * (box[3] - box[1])

    d.text((box[0], box[1] - 34), "吞吐（Mbps，对数刻度）", font=font(17), fill=SUB)
    for exp in range(1, 6):
        v = 10 ** exp
        if math.log10(v) > hi:
            continue
        y = to_y(v)
        d.line([(box[0], y), (box[2], y)], fill=GRID, width=1)
        label = f"{v:g}"
        d.text((box[0] - 12 - tw(d, label, font(16)), y - 10), label, font=font(16), fill=SUB)

    bars = [("TCP", c["tcp_mbps"], GREEN), ("RUDP（自制）", c["rudp_mbps"], BLUE)]
    slot = (box[2] - box[0]) / len(bars)
    for i, (name, value, color) in enumerate(bars):
        cx = box[0] + slot * (i + 0.5)
        width = slot * 0.3
        top = to_y(value)
        d.rectangle([cx - width / 2, top, cx + width / 2, box[3]], fill=color)
        center(d, (cx, top - 24), f"{value:,.2f} Mbps", font(18), INK)
        center(d, (cx, box[3] + 28), name, font(19), INK)
    d.line([(box[0], box[3]), (box[2], box[3])], fill=AXIS, width=2)
    img.save(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成报告图表")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    if BENCH.exists():
        bench = json.loads(BENCH.read_text("utf-8"))
    else:
        print(f"[figures] 找不到 {BENCH}，请先跑 python -m apps.bench")
        bench = {}

    fig_packet_format(out / "02-1-packet-format.png")
    fig_cwnd(out / "05-1-cwnd-curve.png", bench)
    fig_retransmit(out / "05-2-retransmit-ratio.png", bench)
    fig_ab(out / "05-3-fixed-vs-aimd.png", bench)
    fig_e2e(out / "05-4-e2e-lossy.png")
    fig_tcp(out / "05-5-tcp-vs-rudp.png", bench)

    for item in sorted(out.glob("*.png")):
        print(f"[figures] {item.name}  {item.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
