"""生成汇报用 PPT（report/汇报演示.pptx）。

依赖：python-pptx、Pillow（仅生成时需要，运行本项目代码不需要）。
用法：python -m scripts.make_slides
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
IMAGES = ROOT / "report" / "images"
OUT = ROOT / "report" / "汇报演示.pptx"

FONT = "Microsoft YaHei"
INK = RGBColor(0x1B, 0x27, 0x33)
MUTED = RGBColor(0x5B, 0x6B, 0x7B)
ACCENT = RGBColor(0x1F, 0x5F, 0xA8)
ACCENT_SOFT = RGBColor(0xE8, 0xF0, 0xF9)
GREEN = RGBColor(0x2E, 0x8B, 0x57)
RED = RGBColor(0xB0, 0x3A, 0x2E)
DARK = RGBColor(0x15, 0x25, 0x38)
SOFT = RGBColor(0xF6, 0xF8, 0xFA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LINE = RGBColor(0xD8, 0xE0, 0xE8)

W, H = 13.333, 7.5
FOOT = "计算机网络实验 · 刘子杨 / 纪景瑞 / 黎博文"


def rgb_hex(color: RGBColor) -> str:
    return str(color)


def new_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def rect(slide, x, y, w, h, fill=None, line=None, shape=MSO_SHAPE.RECTANGLE, line_w=1.0):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    shp.shadow.inherit = False
    if shp.has_text_frame:
        shp.text_frame.text = ""
    return shp


def text(slide, x, y, w, h, s, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT,
         spacing=1.15, anchor=MSO_ANCHOR.TOP, font=FONT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    lines = s.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        run = p.add_run()
        run.text = line
        f = run.font
        f.name = font
        f.size = Pt(size)
        f.bold = bold
        f.color.rgb = color
    return box


def bullets(slide, x, y, w, items, size=17, gap=0.52, spacing=1.25):
    """items: list of (lead, rest)；lead 加粗着色，rest 常规。"""
    for i, item in enumerate(items):
        lead, rest = item if isinstance(item, tuple) else ("", item)
        box = slide.shapes.add_textbox(Inches(x), Inches(y + i * gap), Inches(w), Inches(gap))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = 0
        tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.line_spacing = spacing
        dot = p.add_run()
        dot.text = "▪  "
        dot.font.name = FONT
        dot.font.size = Pt(size)
        dot.font.color.rgb = ACCENT
        if lead:
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = ACCENT
        r2 = p.add_run()
        r2.text = rest
        r2.font.name = FONT
        r2.font.size = Pt(size)
        r2.font.color.rgb = INK


def header(slide, kicker, title, sub=None):
    rect(slide, 0, 0, W, 0.06, fill=ACCENT)
    if kicker:
        text(slide, 0.75, 0.40, 11.8, 0.3, kicker, size=12, color=ACCENT, bold=True)
    text(slide, 0.75, 0.66, 11.9, 0.7, title, size=30, color=INK, bold=True, spacing=1.0)
    if sub:
        text(slide, 0.75, 1.38, 11.9, 0.4, sub, size=14, color=MUTED)
    else:
        rect(slide, 0.75, 1.38, 0.9, 0.045, fill=ACCENT)


def footer(slide, idx):
    text(slide, 0.75, 6.98, 8.0, 0.3, FOOT, size=10, color=MUTED)
    text(slide, 11.9, 6.98, 0.7, 0.3, f"{idx:02d}", size=10, color=MUTED, align=PP_ALIGN.RIGHT)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def add_pic(slide, name, box, caption=None, cap_size=10.5):
    path = IMAGES / name
    x, y, w, h = box
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    pw, ph = iw * scale, ih * scale
    px, py = x + (w - pw) / 2, y + (h - ph) / 2
    slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(pw), Inches(ph))
    rect(slide, px, py, pw, ph, fill=None, line=LINE, line_w=0.75)
    if caption:
        text(slide, x, y + h + 0.08, w, 0.3, caption, size=cap_size, color=MUTED, align=PP_ALIGN.CENTER)


def add_table(slide, x, y, w, rows, col_w, fs=13, hdr_fs=13, row_h=0.55, header_fill=ACCENT):
    nrows, ncols = len(rows), len(rows[0])
    shape = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(w), Inches(row_h * nrows))
    table = shape.table
    table.first_row = True
    table.horz_banding = False
    for j, cw in enumerate(col_w):
        table.columns[j].width = Inches(cw)
    for i in range(nrows):
        table.rows[i].height = Inches(row_h)
        for j in range(ncols):
            cell = table.cell(i, j)
            cell.margin_left = Inches(0.10)
            cell.margin_right = Inches(0.08)
            cell.margin_top = Inches(0.04)
            cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if i == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = WHITE if i % 2 else SOFT
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.line_spacing = 1.0
            run = p.add_run()
            run.text = str(rows[i][j])
            run.font.name = FONT
            run.font.size = Pt(hdr_fs if i == 0 else fs)
            run.font.bold = i == 0
            run.font.color.rgb = WHITE if i == 0 else INK
    return table


def kpi(slide, x, y, w, h, value, label, color=ACCENT):
    rect(slide, x, y, w, h, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, x + 0.2, y + 0.18, w - 0.4, 0.6, value, size=27, color=color, bold=True)
    text(slide, x + 0.2, y + 0.85, w - 0.4, h - 0.95, label, size=12, color=MUTED, spacing=1.2)


# ---------------------------------------------------------------- slides


def s01_cover(prs):
    slide = new_slide(prs)
    rect(slide, 0, 0, W, H, fill=DARK)
    rect(slide, 0, 0, 0.22, H, fill=ACCENT)
    text(slide, 1.1, 1.05, 11.0, 0.4, "计算机网络实验 · 课程设计汇报", size=14, color=RGBColor(0x8F, 0xB4, 0xDC), bold=True)
    text(slide, 1.1, 1.6, 11.2, 1.4, "基于 UDP 的自定义可靠传输协议", size=40, color=WHITE, bold=True, spacing=1.1)
    text(slide, 1.1, 2.55, 11.2, 0.9, "与校园机房大文件分发系统", size=40, color=WHITE, bold=True, spacing=1.1)
    rect(slide, 1.1, 3.75, 3.2, 0.05, fill=ACCENT)
    text(slide, 1.1, 4.0, 10.6, 0.9,
         "自己实现传输层：序号 / SACK / RTO 自适应 / 滑动窗口 / AIMD，\n"
         "再用真实 socket、弱网中继与 pcapng 抓包验证它到底行不行。",
         size=16, color=RGBColor(0xC9, 0xD6, 0xE4), spacing=1.4)
    text(slide, 1.1, 5.55, 6.2, 0.4, "组长：刘子杨　·　组员：纪景瑞、黎博文", size=14, color=WHITE)
    text(slide, 1.1, 5.95, 6.0, 0.4, "2026-12-07　·　74 个用例全绿　·　4 个真抓包", size=12, color=RGBColor(0x8F, 0xB4, 0xDC))
    text(slide, 7.6, 5.55, 5.0, 0.4, "github.com/mignon659410-code/rudp-campus-distribution",
         size=11, color=RGBColor(0x8F, 0xB4, 0xDC), align=PP_ALIGN.RIGHT)
    notes(slide, "开场 20 秒：我们做的是'自己在 UDP 上造传输层'，不是调库。一句话概括——"
                 "把 TCP 的核心机制从零写一遍，再用数据和抓包证明它对。")


def s02_overview(prs):
    slide = new_slide(prs)
    header(slide, "OVERVIEW", "一页看懂这个项目")
    cards = [
        ("74", "自动化用例全绿\n单元 / 仿真 / 真实 socket 端到端", ACCENT),
        ("43.6×", "与内核 TCP 的耗时比\n1 MB 回环，差距来自用户态逐包处理", INK),
        ("149.328 s", "512 KB、10% 丢包下的端到端耗时\nSHA-256 校验一致", RED),
        ("4", "个真抓包 pcapng\n握手 / 快速重传 / 超时 / 续传", GREEN),
    ]
    w, gap = 2.83, 0.18
    for i, (value, label, color) in enumerate(cards):
        kpi(slide, 0.75 + i * (w + gap), 1.7, w, 1.92, value, label, color)
    bullets(slide, 0.75, 4.0, 11.9, [
        ("协议层：", "16 字节定长头 + CRC32，累积 ACK + SACK，RTO 按 Jacobson/Karels 自适应，滑动窗口按段控"),
        ("拥塞层：", "慢启动 / 拥塞避免 / 快速恢复，另有固定窗口对照，用来证明“机制到底换来了什么”"),
        ("应用层：", "分块 + SHA-256 + 断点续传（`.part` + meta），服务端 LIST/GET/RESUME/QUIT"),
        ("验证层：", "仿真对照（固定 seed）+ 真实 socket 弱网中继 + 原始套接字抓包，每一项结论都能溯源到文件"),
    ], size=16, gap=0.62)
    footer(slide, 2)
    notes(slide, "四个数字是全场的地基：74 个用例说明代码可信，43.6× 说明我们的差距在哪，"
                 "149 秒是诚实数据，4 个抓包是老师最想看的证据。")


def s03_position(prs):
    slide = new_slide(prs)
    header(slide, "POSITIONING", "为什么是这道题：题目池里的空位",
           "选题判据：真实场景 + 自己实现通信机制 + 可量化验证")
    text(slide, 0.75, 1.95, 5.6, 0.35, "题目池 1–4 的共性", size=15, color=ACCENT, bold=True)
    bullets(slide, 0.75, 2.4, 5.6, [
        ("真实场景：", "校园网、医院、课堂、跨设备"),
        ("自研通信：", "至少有一个自己写的协议/服务"),
        ("可量化：", "能耗、时延、丢包率、正确性"),
    ], size=15, gap=0.55)
    text(slide, 0.75, 4.3, 5.6, 0.35, "但这 8 道题都没碰到“传输层”", size=15, color=RED, bold=True)
    text(slide, 0.75, 4.75, 5.6, 1.6,
         "校园网测量只测量、不实现；叫号与答题是 socket 用法练习；\n"
         "WebRTC 传文件调的是现成协议栈。\n"
         "→ 没有人需要解释“为什么重传要这样设计”。",
         size=13, color=MUTED, spacing=1.5)
    rows = [
        ["候选方向", "用到的知识", "缺什么"],
        ["校园网质量测量", "ICMP / 时延统计", "不实现协议"],
        ["医院叫号 / 课堂答题", "TCP socket、并发", "停在应用层，机制是现成的"],
        ["WebRTC 文件传输", "SDP / ICE / DTLS", "传的是别人的协议栈"],
        ["本项目 RUDP", "窗口 / SACK / RTO / AIMD", "—"],
    ]
    add_table(slide, 6.75, 1.95, 5.82, rows, [1.95, 1.95, 1.92], fs=11.5, hdr_fs=11.5, row_h=0.72)
    footer(slide, 3)
    notes(slide, "这一页回答老师第一个问题：为什么不选更“熟悉”的题。判据是三条，本项目正好填上"
                 "“自己实现传输层”这个空位。")


def s04_requirements(prs):
    slide = new_slide(prs)
    header(slide, "REQUIREMENTS", "需求与证据：每条需求都指得出文件",
           "报告第 2 节；需求 F1–F6 全部有可复现证据")
    rows = [
        ["需求", "怎么证明"],
        ["丢包下完整交付", "实验 D：0% / 5% / 10% 三档丢包，三条链路 SHA-256 全部一致"],
        ["选择性重传与窗口控制", "实验 A：重传字节占比 27.5% → 14.3%（10% 丢包）；实验 B 画 cwnd 轨迹"],
        ["拥塞控制", "慢启动 / 拥塞避免 / 快速恢复，与固定窗口 8 对照（fixed 更快，如实写）"],
        ["应用层完整性", "分块 + SHA-256，续传前后哈希一致（F-resume.json）"],
        ["断点续传", "`.part` 长度即偏移：8,388,608 B 处恢复，实发 96,468,992 B"],
        ["可复现", "固定 seed；74 个用例；`python -m scripts.run_checks` 一条命令自检"],
    ]
    add_table(slide, 0.75, 1.86, 11.85, rows, [3.0, 8.85], fs=14, hdr_fs=14, row_h=0.66)
    footer(slide, 4)
    notes(slide, "需求不是列功能，而是列'证据'。老师问任何一条，我都能定位到 JSON 或日志。")


def s05_architecture(prs):
    slide = new_slide(prs)
    header(slide, "ARCHITECTURE", "三层结构：业务无关的传输层")

    bands = [
        ("应用层", 1.85, ACCENT_SOFT, ACCENT,
         "apps/server.py  ·  apps/client.py  ·  apps/fileproto.py  ·  apps/bench.py",
         "LIST / GET / RESUME / QUIT　|　分块 64 KB　|　SHA-256　|　断点续传"),
        ("传输层", 3.15, RGBColor(0xEF, 0xF6, 0xF1), GREEN,
         "rudp/sender.py  ·  rudp/receiver.py  ·  rudp/packet.py  ·  rudp/congestion.py",
         "滑动窗口　|　累积 ACK + SACK　|　RTO 自适应　|　快速重传 / 恢复　|　AIMD"),
        ("承载层", 4.45, RGBColor(0xFB, 0xF0, 0xEF), RED,
         "UDP socket（真实）  ·  apps/lossy_proxy.py（弱网中继）  ·  rudp/link.py（单线程仿真）",
         "回环 / 真网卡　|　定点丢包与时延　|　固定 seed 可复现"),
    ]
    for label, y, fill, color, mods, detail in bands:
        rect(slide, 0.75, y, 8.55, 1.05, fill=fill, line=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, 0.95, y + 0.13, 1.3, 0.35, label, size=15, color=color, bold=True)
        text(slide, 2.25, y + 0.10, 6.85, 0.4, mods, size=11.5, color=INK)
        text(slide, 2.25, y + 0.55, 6.85, 0.4, detail, size=11.5, color=MUTED)

    text(slide, 0.95, 5.75, 4.2, 0.35, "调用链（一次 GET）", size=13, color=ACCENT, bold=True)
    text(slide, 0.75, 6.12, 8.6, 0.8,
         "client.download → RudpConnection.connect → sendall(命令) → recv_line(OK size sha256)\n"
         "→ recv_exact(数据) → 落 `.part` → 校验 → os.replace 成正式文件",
         size=11, color=MUTED, spacing=1.4)

    rect(slide, 9.6, 1.85, 3.0, 3.65, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 9.8, 2.0, 2.6, 0.35, "规模", size=13, color=ACCENT, bold=True)
    for i, (k, v) in enumerate([
        ("Python 模块", "12 个"),
        ("代码量", "约 1,900 行"),
        ("第三方依赖", "无（仅标准库）"),
        ("测试", "8 文件 / 74 用例"),
        ("文档", "10 篇 + 协议规范"),
    ]):
        text(slide, 9.8, 2.45 + i * 0.58, 2.6, 0.3, k, size=11.5, color=MUTED)
        text(slide, 9.8, 2.45 + i * 0.58, 2.55, 0.3, v, size=12.5, color=INK, bold=True, align=PP_ALIGN.RIGHT)
    footer(slide, 5)
    notes(slide, "强调分层：传输层不依赖业务代码，所以能单独测、单独仿真。调用链那一行是为了应对"
                 "'一次下载到底经过哪些函数'这种追问。")


def s06_packet(prs):
    slide = new_slide(prs)
    header(slide, "PROTOCOL", "报文格式：16 字节定长头 + CRC32")
    add_pic(slide, "02-1-packet-format.png", (0.75, 1.55, 11.85, 4.1))
    for i, (lead, rest) in enumerate([
        ("SACK 放 ACK 载荷：", "DATA 头保持 16 字节最紧，不用改报文格式就能加选择性确认"),
        ("MSS 1200：", "留出 IP + UDP 头余量，避免分片——分片丢失会连带整包重传"),
        ("CRC32 覆盖头 + 载荷：", "校验失败直接丢包，交给重传，而不是把坏数据往上递"),
    ]):
        text(slide, 0.75 + i * 3.95, 5.95, 3.75, 0.9, f"{lead}\n{rest}", size=11.5, color=INK, spacing=1.35)
    footer(slide, 6)
    notes(slide, "抓包时按字节对：魔数 RU、类型、Seq、Ack、Window、Length、CRC。"
                 "E 证据里的十六进制视图就是照这张图讲的。")


def s07_mechanisms(prs):
    slide = new_slide(prs)
    header(slide, "MECHANISM", "四个机制，每个都有代码位置与证据")
    rows = [
        ["机制", "做法", "代码", "证据"],
        ["滑动窗口", "按段控窗，上限 min(cwnd, peer_window)", "sender.py", "实验 A/B 的吞吐与 cwnd"],
        ["累积 ACK + SACK", "左闭右开区间，最多带 3 块", "packet.py / receiver.py", "E-sack 帧 41–45"],
        ["RTO 自适应", "Jacobson/Karels + 采样三道门槛", "sender.py", "E-timeout：间隔 62 ms 重传"],
        ["快速重传与恢复", "3 个重复 ACK 触发，每次丢失只减半一次", "congestion.py", "E-fast-retransmit 帧 46"],
    ]
    add_table(slide, 0.75, 1.75, 11.85, rows, [2.3, 4.85, 2.35, 2.35], fs=12.5, hdr_fs=13, row_h=0.78)
    text(slide, 0.75, 5.95, 11.85, 0.7,
         "关键细节：快速重传按“丢失事件”去重（`_fast_retx_base`）——否则一次丢包会连续减半，把 cwnd 打到 3。",
         size=12.5, color=ACCENT)
    footer(slide, 7)
    notes(slide, "这页是答辩主战场。每个机制都说清三件事：怎么做、写在哪、哪张图能证明。")


def s08_cwnd(prs):
    slide = new_slide(prs)
    header(slide, "EXPERIMENT B", "拥塞窗口真的在动吗")
    add_pic(slide, "05-1-cwnd-curve.png", (0.75, 1.62, 7.3, 4.45),
            caption="512 KB、5% 丢包；固定窗口恒为 8，AIMD 在丢包后回落再线性增长")
    text(slide, 8.4, 1.75, 4.2, 0.35, "看到了什么", size=13, color=ACCENT, bold=True)
    bullets(slide, 8.4, 2.2, 4.2, [
        ("锯齿是真的：", "2.0 → 19.6 → 回落"),
        ("恢复也是真的：", "快速恢复期内 cwnd 按重复 ACK 膨胀"),
        ("但更慢：", "AIMD 2.48 s vs 固定窗口 8 的 1.93 s"),
    ], size=12.5, gap=0.82)
    rect(slide, 8.4, 4.75, 4.2, 1.45, fill=RGBColor(0xFB, 0xF0, 0xEF), line=RED, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 8.6, 4.87, 3.85, 1.2,
         "诚实结论：仿真器只注随机丢包、没有排队，\n所以砍窗只有代价没有收益。要证明 AIMD 的优势，\n得给仿真器加瓶颈队列。",
         size=10.5, color=INK, spacing=1.3)
    footer(slide, 8)
    notes(slide, "这一页是全组最关键的'敢讲缺点'：曲线确实在动，但在随机丢包模型下 AIMD 更慢，"
                 "我们把它写进报告和图表注释，而不是藏起来。")


def s09_exp_a(prs):
    slide = new_slide(prs)
    header(slide, "EXPERIMENT A", "回退 N vs 选择重传：省字节不等于省时间")
    add_pic(slide, "05-2-retransmit-ratio.png", (0.75, 1.62, 7.9, 4.15))
    text(slide, 8.95, 1.7, 3.6, 0.35, "512 KB，3 个种子平均", size=12, color=MUTED)
    bullets(slide, 8.95, 2.15, 3.65, [
        ("10% 丢包：", "重传占比 27.5% → 14.3%"),
        ("但耗时：", "4.24 s → 9.84 s，反而慢一倍"),
        ("原因：", "选择重传要等超时才能补齐缺口"),
        ("5% 时：", "两者基本持平（2.64 vs 2.48 s）"),
    ], size=12.5, gap=0.66)
    text(slide, 8.95, 5.2, 3.65, 1.0,
         "结论：省带宽 ≠ 省时间。高丢包下“等缺口补齐”比“整窗重发”更贵。",
         size=12, color=ACCENT, spacing=1.35)
    footer(slide, 9)
    notes(slide, "这条反直觉结论很加分：学生常以为选择性重传一定更好，我们用数据说明它的代价在超时等待上。")


def s10_app(prs):
    slide = new_slide(prs)
    header(slide, "APPLICATION", "分发与续传：把“可靠”接到真实文件上")
    add_pic(slide, "05-F-resume-frames.png", (0.75, 1.68, 6.55, 3.9),
            caption="F-resume 第 4 帧：负载里能看到 RESUME big.bin 8388608")
    steps = [
        ("`.part` 8,388,608 B", "上次中断留下的已下载部分"),
        ("RESUME 8,388,608", "客户端把偏移告诉服务端"),
        ("实发 96,468,992 B", "只补剩下的部分，不重传已完成的"),
        ("成品 104,857,600 B", "SHA-256 …0bd72ef6 一致，45.531 s"),
    ]
    for i, (lead, rest) in enumerate(steps):
        y = 1.75 + i * 1.02
        rect(slide, 7.7, y, 0.34, 0.34, fill=ACCENT, shape=MSO_SHAPE.OVAL)
        text(slide, 7.7, y + 0.04, 0.34, 0.3, str(i + 1), size=11, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
        text(slide, 8.2, y - 0.02, 4.4, 0.35, lead, size=13, color=INK, bold=True)
        text(slide, 8.2, y + 0.32, 4.4, 0.5, rest, size=11, color=MUTED, spacing=1.25)
    footer(slide, 10)
    notes(slide, "续传的坑：必须校验整个 .part，而不是只校验新收到的部分，否则半截文件会通过检查。")


def s11_exp_d(prs):
    slide = new_slide(prs)
    header(slide, "EXPERIMENT D", "真实 socket + 丢包中继：端到端会怎样")
    add_pic(slide, "05-4-e2e-lossy.png", (0.75, 1.62, 8.05, 4.0))
    text(slide, 9.1, 1.7, 3.5, 0.35, "512 KB，seed 7", size=12, color=MUTED)
    bullets(slide, 9.1, 2.15, 3.5, [
        ("0%：", "0.250 s，16.78 Mbps"),
        ("5%：", "19.875 s，0.21 Mbps"),
        ("10%：", "149.328 s，0.03 Mbps"),
    ], size=12.5, gap=0.62)
    text(slide, 9.1, 4.35, 3.55, 1.3,
         "三次传输 SHA-256 全部一致。\n慢不是因为带宽或窗口：约 44 次丢失，\n每次都在等 RTO 退避。",
         size=11.5, color=INK, spacing=1.35)
    footer(slide, 11)
    notes(slide, "149 秒是全场最容易被质疑的数字，必须能立刻解释：44 次丢失 × RTO 等待 + 线程抖动，"
                 "并且在 docs/07 里做过归因实验（窗口 256、rto_min 扫描、退避重置）。")


def s12_tcp(prs):
    slide = new_slide(prs)
    header(slide, "EXPERIMENT C", "与内核 TCP 的差距：43.6× 花在哪", )
    add_pic(slide, "05-5-tcp-vs-rudp.png", (0.75, 1.62, 7.0, 3.6))
    rows = [
        ["因素", "量级", "说明"],
        ["逐包 recvfrom + settimeout", "主要", "每包两次系统调用 + 超时管理"],
        ["用户态拷贝与 CRC32", "次要", "Python 层 bytes 拼接"],
        ["无批量收发（无 sendmmsg）", "次要", "每段一次 sendto"],
        ["内核 TCP 的 GRO/GSO / 零拷贝", "对比项", "用户态 Python 拿不到"],
    ]
    add_table(slide, 7.95, 1.72, 4.65, rows, [1.9, 0.75, 2.0], fs=10.5, hdr_fs=11, row_h=0.72)
    text(slide, 0.75, 5.55, 11.85, 0.8,
         "TCP 0.9 ms（9,216 Mbps）　RUDP 39.7 ms（211.4 Mbps）　→　差距在执行效率，不在协议正确性。",
         size=13.5, color=ACCENT, spacing=1.3)
    footer(slide, 12)
    notes(slide, "这里要主动说'我们慢在哪'，并且给出改进路径（批量 I/O、select 替代 20 ms 轮询），"
                 "而不是辩解说 Python 慢所以不算。")


def s13_pcap(prs):
    slide = new_slide(prs)
    header(slide, "EVIDENCE", "真抓包：机制在报文里长什么样")
    add_pic(slide, "05-E-sack-frames.png", (0.75, 1.6, 5.9, 3.75),
            caption="帧 41/42/45 都停在 ACK=12，第 45 帧同时报 SACK [13,16)")
    add_pic(slide, "05-E-timeout-frames.png", (6.85, 1.6, 5.75, 3.75),
            caption="Seq=0 重发，间隔约 62 ms，正好是当时的 RTO")
    text(slide, 0.75, 5.85, 11.85, 0.85,
         "捕获点要写清楚：本机装不上 Npcap 时用管理员 Python 原始套接字抓回环，再交给 TShark 5.0.0 解码；"
         "Lua 解析器 `course-rudp.lua` 把自定义头展开成字段。",
         size=11.5, color=MUTED, spacing=1.35)
    footer(slide, 13)
    notes(slide, "老师最爱问'这是真抓的吗'。回答：4 个 pcapng 按帧号可复核，E-F-frames.json 记录了每张图的帧号，"
                 "reproduce-e-f.py 能一键重跑。")


def s14_pitfalls(prs):
    slide = new_slide(prs)
    header(slide, "PITFALLS", "四个坑：从 60 KB/s 到能用的全过程")
    items = [
        ("① 静默死亡的线程", "Windows 收到 ICMP 端口不可达后，下一次 recvfrom 抛 WSAECONNRESET；"
                          "ioctl 方案在 Python 里不可用，改为在收包层吞掉。"),
        ("② 幽灵代理", "旧中继只置停止位、不关 socket，转发线程继续把 SYNACK 发往死端口；"
                     "修复是显式 close()。"),
        ("③ 每轮只收一个包", "20 ms 超时下上限约 60 KB/s；改成非阻塞批量收 256 个，吞吐立刻一个数量级。"),
        ("④ RTT 采样被污染", "重传段与停顿后的 ACK 把 srtt 撑到秒级；加三道门槛 + 握手时 seed_rtt。"),
    ]
    for i, (title, body) in enumerate(items):
        x = 0.75 + (i % 2) * 6.1
        y = 1.75 + (i // 2) * 2.35
        rect(slide, x, y, 5.7, 2.05, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, x + 0.28, y + 0.2, 5.15, 0.4, title, size=14.5, color=ACCENT, bold=True)
        text(slide, x + 0.28, y + 0.7, 5.15, 1.2, body, size=11.5, color=INK, spacing=1.4)
    footer(slide, 14)
    notes(slide, "四个坑都是真实踩过的，每个都有'现象—定位—修复'三句话，比背概念有说服力。")


def s15_close(prs):
    slide = new_slide(prs)
    header(slide, "WRAP UP", "分工、复现与一句话总结")
    people = [("刘子杨", "组长 · 传输层", "packet / sender / receiver"),
              ("纪景瑞", "拥塞与仿真", "congestion / link / bench"),
              ("黎博文", "应用层与验证", "server / client / e2e_lossy")]
    for i, (name, role, files) in enumerate(people):
        x = 0.75 + i * 4.0
        rect(slide, x, 1.72, 3.75, 1.35, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, x + 0.25, 1.88, 3.3, 0.35, name, size=15, color=INK, bold=True)
        text(slide, x + 0.25, 2.28, 3.3, 0.3, role, size=11.5, color=ACCENT)
        text(slide, x + 0.25, 2.6, 3.3, 0.3, files, size=10.5, color=MUTED)

    rect(slide, 0.75, 3.35, 11.85, 1.55, fill=DARK, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 1.0, 3.52, 11.3, 1.3,
         "python -m scripts.run_checks　　　　# 编译 + 74 用例 + 仿真冒烟\n"
         "python -m apps.bench --only a,b,c --payload 524288\n"
         "python -m scripts.e2e_lossy --losses 0 0.05 0.10 --size 524288",
         size=11.5, color=RGBColor(0xC9, 0xD6, 0xE4), spacing=1.5, font="Consolas")

    text(slide, 0.75, 5.3, 11.85, 1.2,
         "可靠性不是 UDP 的属性，而是我们在它之上做的工程：\n"
         "序号、确认、重传、窗口、拥塞控制——每一条都要有数据和抓包能指认。",
         size=17, color=INK, spacing=1.5)
    footer(slide, 15)
    notes(slide, "结尾落在'工程'两个字上：我们不是发现 UDP 可靠，而是把不可靠变成可用，并且诚实报告它哪里还不够。")


def main() -> int:
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    for fn in (s01_cover, s02_overview, s03_position, s04_requirements, s05_architecture,
               s06_packet, s07_mechanisms, s08_cwnd, s09_exp_a, s10_app, s11_exp_d,
               s12_tcp, s13_pcap, s14_pitfalls, s15_close):
        fn(prs)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"[slides] {OUT}  {OUT.stat().st_size // 1024} KB  {len(prs.slides)} 页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
