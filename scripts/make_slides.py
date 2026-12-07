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
    text(slide, 1.1, 1.0, 11.0, 0.4, "计算机网络实验 · 课程设计汇报", size=14, color=RGBColor(0x8F, 0xB4, 0xDC), bold=True)
    text(slide, 1.1, 1.55, 11.2, 1.4, "基于 UDP 的自定义可靠传输协议", size=40, color=WHITE, bold=True, spacing=1.1)
    text(slide, 1.1, 2.5, 11.2, 0.9, "与校园机房大文件分发系统", size=40, color=WHITE, bold=True, spacing=1.1)
    rect(slide, 1.1, 3.7, 3.2, 0.05, fill=ACCENT)
    text(slide, 1.1, 3.95, 10.6, 1.0,
         "从机房分发的真实痛点出发：UDP 缺什么、我们补了什么、\n"
         "补的过程中踩了哪些坑、哪些做法算得上创新。",
         size=16, color=RGBColor(0xC9, 0xD6, 0xE4), spacing=1.4)
    text(slide, 1.1, 5.5, 6.2, 0.4, "组长：刘子杨　·　组员：纪景瑞、黎博文", size=14, color=WHITE)
    text(slide, 1.1, 5.9, 6.4, 0.4, "2026-12-07　·　74 个用例全绿　·　4 个真抓包", size=12, color=RGBColor(0x8F, 0xB4, 0xDC))
    text(slide, 7.6, 5.5, 5.0, 0.4, "github.com/mignon659410-code/rudp-campus-distribution",
         size=11, color=RGBColor(0x8F, 0xB4, 0xDC), align=PP_ALIGN.RIGHT)
    notes(slide, "开场 20 秒：先给场景，再给身份。我们不是调库，是在 UDP 上自己造一层传输，"
                 "并用三种手段证明它确实能干活。")


def s02_background(prs):
    slide = new_slide(prs)
    header(slide, "CONTEXT", "背景：机房分发为什么需要“自己的传输层”",
           "真实场景 + 真实约束，决定了这道题不是“再写一个 TCP 外壳”")
    bullets(slide, 0.75, 1.72, 6.5, [
        ("4 GB 镜像 × 200 台机器：", "课前一小时集中分发，时间窗口很窄，重传一个字节都要算成本。"),
        ("网络不可控：", "机房交换机、无线回程、虚拟机网卡都会丢包，且丢得没有规律。"),
        ("TCP 是黑盒：", "想换重传或拥塞策略要动内核；实验课上也没法演示“为什么这样设计”。"),
        ("教学要能复现：", "同一份数据、同一个 seed，必须反复跑出同一张图、同一组数。"),
    ], size=14, gap=1.05)

    rect(slide, 7.6, 1.72, 5.0, 3.45, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 7.9, 1.9, 4.4, 0.35, "硬约束（决定技术选型）", size=12.5, color=ACCENT, bold=True)
    text(slide, 7.9, 2.35, 4.4, 3.1,
         "不能改内核、不能改交换机\n"
         "只能单机 Python 实现\n"
         "3 人、2–4 周\n"
         "每一条结论都要有文件能指认",
         size=13, color=INK, spacing=2.0)

    rect(slide, 0.75, 5.75, 11.85, 0.85, fill=ACCENT_SOFT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 1.0, 5.92, 11.4, 0.6,
         "→ 结论：要能在同一台机器上注入丢包、观察窗口、定位重传，只能自己造一层，并且让它接上真实文件分发。",
         size=14, color=ACCENT, bold=True)
    notes(slide, "背景要讲出“不得不做”的感觉：时间是死的、网络是坏的、TCP 是不能改的。"
                 "这一页结束后，老师应该已经接受“自己实现传输层”是合理选择。")
    footer(slide, 2)


def s03_problem(prs):
    slide = new_slide(prs)
    header(slide, "PROBLEM", "UDP 给了什么，又缺什么",
           "把“不可靠”拆成六个可逐项实现、逐项验证的缺口")

    rect(slide, 0.75, 1.72, 5.5, 3.5, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 1.0, 1.9, 5.0, 0.35, "UDP 已经给的", size=13, color=MUTED, bold=True)
    text(slide, 1.0, 2.35, 5.0, 3.1,
         "端口复用，多个会话互不干扰\n"
         "16 位校验和，坏包能被识别\n"
         "保留报文边界，不必自己做粘包拆包\n"
         "无连接，开销小、启动快",
         size=13, color=INK, spacing=2.0)

    rect(slide, 6.55, 1.72, 6.05, 3.5, fill=RGBColor(0xF7, 0xFB, 0xF8), line=GREEN, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 6.8, 1.9, 5.6, 0.35, "需要补上的六件事", size=13, color=GREEN, bold=True)
    text(slide, 6.8, 2.32, 5.6, 3.2,
         "① 有序交付：乱序到达要能重排\n"
         "② 丢包重传：超时与快速重传两条路径\n"
         "③ 去重：重传不能变成重复写入\n"
         "④ 窗口与流控：不让接收方被淹没\n"
         "⑤ 拥塞控制：丢包时主动降速\n"
         "⑥ 连接管理：握手、关闭、半开连接",
         size=12.5, color=INK, spacing=1.75)

    text(slide, 0.75, 5.52, 11.85, 0.6,
         "→ 我们的判断：这六件事每一块都能单独设计、单独测试——这就是分阶段实现、分实验验证的依据。",
         size=13.5, color=ACCENT, bold=True)
    notes(slide, "这一页是把“不可靠”翻译成工程清单。讲的时候手指着右边六条："
                 "后面每一页机制、每一个实验，都对应这里的某一条。")
    footer(slide, 3)


def s04_goal(prs):
    slide = new_slide(prs)
    header(slide, "GOAL", "目标：做到什么程度算成功",
           "五条判据，每条都指向一个能打开的文件或一条能重跑的命令")
    rows = [
        ["要做到", "判据", "证据"],
        ["丢包下完整交付", "0% / 5% / 10% 三档丢包，成品 SHA-256 全部一致", "实验 D"],
        ["少发无用字节", "同一丢包率下，重传字节占比明显下降", "实验 A：25.7% → 14.3%"],
        ["拥塞行为可控", "cwnd 有慢启动与回落，并与固定窗口对照", "实验 B 曲线"],
        ["中断后可续传", "从 8,388,608 B 处恢复，成品哈希仍一致", "F-resume 日志"],
        ["别人能一键复现", "一条命令跑完 74 个用例 + 仿真冒烟", "run_checks"],
    ]
    add_table(slide, 0.75, 1.72, 11.85, rows, [2.7, 6.3, 2.85], fs=12.5, hdr_fs=13, row_h=0.74)
    text(slide, 0.75, 6.22, 11.85, 0.5,
         "写进报告的不是“我们实现了”，而是“在什么条件下、用什么数字证明了”。",
         size=12.5, color=MUTED)
    notes(slide, "目标页要先把验收标准摆出来，后面所有内容都在还这五笔账。")
    footer(slide, 4)


def s05_design(prs):
    slide = new_slide(prs)
    header(slide, "DESIGN", "总体设计：三层结构 + 双轨验证",
           "传输层与业务解耦：换应用不用改协议，换验证方式不用改代码")

    bands = [
        ("应用层", ACCENT, ACCENT_SOFT, "apps/server.py · apps/client.py · apps/fileproto.py",
         "LIST / GET / RESUME / QUIT　｜　分块 64 KB　｜　SHA-256　｜　断点续传"),
        ("传输层", GREEN, RGBColor(0xF2, 0xFB, 0xF5), "rudp/sender.py · receiver.py · packet.py · congestion.py",
         "滑动窗口　｜　累积 ACK + SACK　｜　RTO 自适应　｜　快速重传 / 恢复　｜　AIMD"),
        ("承载层", RED, RGBColor(0xFD, 0xF4, 0xF3), "UDP socket · apps/lossy_proxy.py · rudp/link.py",
         "回环或真网卡　｜　定点丢包与时延　｜　固定 seed 可复现"),
    ]
    for i, (name, color, soft, files, detail) in enumerate(bands):
        y = 1.78 + i * 1.2
        rect(slide, 0.75, y, 7.7, 1.04, fill=soft, line=color, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, 0.98, y + 0.12, 1.2, 0.35, name, size=14, color=color, bold=True)
        text(slide, 2.2, y + 0.1, 6.0, 0.32, files, size=11, color=INK)
        text(slide, 2.2, y + 0.5, 6.0, 0.4, detail, size=10, color=MUTED)

    rect(slide, 8.7, 1.78, 3.9, 3.55, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 8.95, 1.95, 3.45, 0.35, "双轨验证", size=13, color=ACCENT, bold=True)
    text(slide, 8.95, 2.4, 3.45, 2.8,
         "① 确定性仿真\n   固定 seed，结果可复算\n\n"
         "② 真实 socket\n   经丢包中继，验端到端\n\n"
         "③ 原始套接字抓包\n   pcapng + Lua 解码",
         size=11.5, color=INK, spacing=1.6)

    text(slide, 0.75, 5.6, 11.85, 0.3, "调用链（一次 GET）", size=12, color=ACCENT, bold=True)
    text(slide, 0.75, 5.96, 11.85, 0.9,
         "client.download → RudpConnection.connect → sendall(命令) → recv_line(OK size sha256)\n"
         "→ recv_exact(数据) → 落 `.part` → 校验 → os.replace 成正式文件",
         size=12, color=INK, spacing=1.5)
    notes(slide, "讲结构只讲一句话：上面是业务，中间是协议，下面是真实的网络；三层各自能单独测。")
    footer(slide, 5)


def s06_packet(prs):
    slide = new_slide(prs)
    header(slide, "PROTOCOL", "报文格式：16 字节定长头 + CRC32",
           "头越小，每段能装的货越多；信息分层放，DATA 头保持最紧")
    add_pic(slide, "02-1-packet-format.png", (0.75, 1.72, 11.85, 3.6))
    cols = [
        ("SACK 放 ACK 载荷", "不改 DATA 头就能加选择性确认，接收方顺手把缺口报回来。"),
        ("MSS = 1200", "给 IP + UDP 头留出余量，避免分片——分片丢了要整包重传。"),
        ("CRC32 覆盖头 + 载荷", "校验失败直接丢包交给重传，绝不把坏数据往上层递。"),
    ]
    for i, (title, body) in enumerate(cols):
        x = 0.75 + i * 4.02
        text(slide, x, 5.6, 3.7, 0.3, title, size=12.5, color=ACCENT, bold=True)
        text(slide, x, 5.95, 3.7, 0.85, body, size=11.5, color=INK, spacing=1.35)
    notes(slide, "格式页别逐字节念，只讲三个取舍：头为什么短、SACK 为什么不占 DATA 头、MSS 为什么是 1200。")
    footer(slide, 6)


def s07_window(prs):
    slide = new_slide(prs)
    header(slide, "MECHANISM 1", "窗口与确认：既不淹没接收方，也不停下来等",
           "对应第 3 页的第 ①③④ 条：有序、去重、流控")
    bullets(slide, 0.75, 1.72, 5.6, [
        ("按段控窗：", "上限 min(cwnd, peer_window)，窗口单位是“段”而不是字节，和 MSS 对齐。"),
        ("累积 ACK + SACK：", "ACK 号表示“这之前全收到”；SACK 块报“这些我也收到了”，左闭右开、最多 3 块。"),
        ("窗口回填：", "接收方把空闲槽位塞进 ACK 的 window 字段；对方报 0 时按 1 处理，避免永久死锁。"),
    ], size=13, gap=1.3)
    add_pic(slide, "05-E-sack-frames.png", (6.55, 1.7, 6.1, 1.87),
            caption="帧 41/42/45 都停在 ACK=12，第 45 帧同时报 SACK [13,16)")
    text(slide, 6.55, 4.05, 6.1, 1.6,
         "这段抓包说明：接收方手里有 13–15 号段，ACK 号不能前移，但 SACK 已经把缺口报清楚了——"
         "发送端只需补 12 号这一段，而不是把 13 以后全部重发。",
         size=11.5, color=MUTED, spacing=1.5)
    text(slide, 0.75, 5.45, 5.6, 0.9,
         "→ 一句话：ACK 说“到哪儿了”，SACK 说“手上有什么”，窗口说“还装得下多少”。",
         size=13, color=ACCENT, bold=True, spacing=1.4)
    notes(slide, "这页最容易讲清楚：ACK 是“到哪儿了”，SACK 是“我手上有哪些”，两者配合才不用盲目重发。")
    footer(slide, 7)


def s08_rto(prs):
    slide = new_slide(prs)
    header(slide, "MECHANISM 2", "RTO：把“等多久”变成可测量的问题",
           "对应第 3 页的第 ② 条：超时重传的前提是 RTO 得准")
    bullets(slide, 0.75, 1.72, 5.6, [
        ("Jacobson/Karels：", "srtt、rttvar 指数平滑，rto = srtt + 4·rttvar，按 RFC 6298 的系数。"),
        ("三道采样门槛：", "只采未重传的段；只采发送时间晚于上一个 ACK 的段；样本不超过 2×RTO。"),
        ("握手时 seed_rtt：", "用 SYN→SYNACK 的实测时延预置 srtt，回环上从 0.3 s 起步降到毫秒级。"),
        ("超时退避：", "每次翻倍、上限 8 s；连续 12 次判死，避免无限等待。"),
    ], size=12.5, gap=1.1)
    add_pic(slide, "05-E-timeout-frames.png", (6.55, 1.7, 6.1, 1.7),
            caption="帧 6 / 7：Seq=0 重发，间隔 62 ms，正好是当时的 RTO")
    text(slide, 6.55, 4.05, 6.1, 1.6,
         "这 62 ms 不是猜的：它是 srtt + 4·rttvar 算出来的当时值，抓包能逐帧对上，"
         "这也是我们后来敢动 RTO 采样的底气。",
         size=11.5, color=MUTED, spacing=1.5)
    text(slide, 0.75, 5.8, 5.6, 0.9,
         "→ 一句话：RTO 不是常数，是被测量出来的；采样错了，重传策略再对也没用。",
         size=13, color=ACCENT, bold=True, spacing=1.4)
    notes(slide, "RTO 页的重点是“为什么需要三道门槛”，这是踩过坑之后的经验，不是教科书抄的。")
    footer(slide, 8)


def s09_fast(prs):
    slide = new_slide(prs)
    header(slide, "MECHANISM 3", "快速重传与快速恢复：别让一次丢包打到 3",
           "对应第 3 页的第 ②⑤ 条：重传要快，降速要克制")
    bullets(slide, 0.75, 1.72, 6.6, [
        ("3 个重复 ACK：", "不等到 RTO 就重传，这在弱网下能把等待时间从秒级压到毫秒级。"),
        ("按“丢失事件”去重：", "同一 base 只减半一次（`_fast_retx_base`）——否则一次丢包会连续减半，把 cwnd 打到 3。"),
        ("快速恢复而非慢启动：", "ssthresh = cwnd/2，cwnd = ssthresh + 3，恢复期内每来一个重复 ACK 膨胀 1。"),
        ("恢复退出：", "新 ACK 到达时收敛回 ssthresh，回到拥塞避免，不再继续膨胀。"),
    ], size=12.5, gap=1.15)

    stats = [("2.0 → 19.6", "cwnd 轨迹（见实验 B）", ACCENT),
             ("1 次", "一次丢失只减半一次", GREEN),
             ("4 个用例", "覆盖触发、去重、膨胀、退出", RED)]
    for i, (value, label, color) in enumerate(stats):
        y = 1.72 + i * 1.32
        rect(slide, 7.6, y, 5.0, 1.12, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, 7.85, y + 0.16, 4.5, 0.5, value, size=22, color=color, bold=True)
        text(slide, 7.85, y + 0.68, 4.5, 0.35, label, size=11, color=MUTED)
    text(slide, 0.75, 5.72, 6.6, 0.9,
         "→ 一句话：快速重传解决“等太久”，丢失事件去重解决“降太多”，缺一不可。",
         size=13, color=ACCENT, bold=True, spacing=1.4)
    notes(slide, "这页的杀手锏是“一次丢失只减半一次”：如果不做去重，cwnd 会被打到 3，"
                 "吞吐直接掉一个数量级——这是我们调性能时最痛的一处。")
    footer(slide, 9)


def s10_app(prs):
    slide = new_slide(prs)
    header(slide, "APPLICATION", "接到真实文件：分块、校验、断点续传",
           "协议再好，最终要能落成一个字节都不差的文件")
    add_pic(slide, "05-F-resume-frames.png", (0.75, 1.7, 6.4, 2.85),
            caption="F-resume 第 4 帧：负载里能看到 RESUME big.bin 8388608")
    steps = [
        ("`.part` 8,388,608 B", "上次中断留下的已下载部分"),
        ("RESUME 8,388,608", "客户端把偏移告诉服务端"),
        ("实发 96,468,992 B", "只补剩下的部分，不重传已完成的"),
        ("成品 104,857,600 B", "SHA-256 …0bd72ef6 一致，45.531 s"),
    ]
    for i, (lead, rest) in enumerate(steps):
        y = 1.75 + i * 1.02
        rect(slide, 7.55, y, 0.34, 0.34, fill=ACCENT, shape=MSO_SHAPE.OVAL)
        text(slide, 7.55, y + 0.04, 0.34, 0.3, str(i + 1), size=11, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
        text(slide, 8.05, y - 0.02, 4.55, 0.35, lead, size=13, color=INK, bold=True)
        text(slide, 8.05, y + 0.32, 4.55, 0.5, rest, size=11, color=MUTED, spacing=1.25)
    text(slide, 0.75, 5.0, 6.4, 0.7,
         "坑：必须校验整个 .part，而不是只校验新收到的部分——否则半截文件会通过检查。",
         size=11.5, color=RED, spacing=1.3)
    notes(slide, "应用层这页证明“能用”：断点续传是分发场景最刚需的功能，而且哈希能自证。")
    footer(slide, 10)


def s11_pitfalls(prs):
    slide = new_slide(prs)
    header(slide, "PITFALLS", "问题一：吞吐被压到 60 KB/s，四个坑",
           "第一版真实 socket 只有 60 KB/s；四个坑是逐个定位、逐个修掉的")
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
        y = 1.7 + (i // 2) * 2.35
        rect(slide, x, y, 5.7, 2.05, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, x + 0.28, y + 0.2, 5.15, 0.4, title, size=14, color=ACCENT, bold=True)
        text(slide, x + 0.28, y + 0.7, 5.15, 1.2, body, size=11.5, color=INK, spacing=1.4)
    notes(slide, "四个坑每个都是“现象—定位—修复”三句话。老师爱听这种，因为它证明你真跑过。")
    footer(slide, 11)


def s12_attribution(prs):
    slide = new_slide(prs)
    header(slide, "PITFALLS", "问题二：10% 丢包还要 149 秒，慢在哪",
           "不猜，逐个做对照实验把嫌疑排掉")
    rows = [
        ["怀疑", "怎么试", "结果"],
        ["窗口太小", "窗口 64 → 256", "104.81 s，几乎无改善 → 排除"],
        ["RTO 下限太高", "rto_min 扫 0.05 / 0.10 / 0.20 / 0.30", "0.05 最好（4.95 s），抬高反而更慢 → 确认"],
        ["退避后重置 srtt", "按 RFC 6298 §5.7 改一版", "5% 从 3.72 s 变 15.50 s → 回滚"],
        ["丢失后补缺口", "`_retransmit_next_gap` A/B 对照", "10% 下 88.02 s vs 122.91 s → 删除"],
    ]
    add_table(slide, 0.75, 1.72, 11.85, rows, [2.4, 5.15, 4.3], fs=12, hdr_fs=12.5, row_h=0.82)
    text(slide, 0.75, 5.9, 11.85, 0.9,
         "→ 归因：约 44 次丢失 × 每次 1–3.4 s 的 RTO 等待 ≈ 149 s；剩余抖动来自线程调度与 20 ms 轮询粒度。",
         size=13, color=ACCENT, bold=True, spacing=1.3)
    notes(slide, "这页是全组最有说服力的地方：不是解释一句“Python 慢”，而是四次对照实验。"
                 "149 秒要能当场拆开算给老师听。")
    footer(slide, 12)


def s13_innovation(prs):
    slide = new_slide(prs)
    header(slide, "INSIGHT", "创新点：四个“不这么做就踩坑”的设计",
           "不是发明新协议，而是在工程约束下做出的四个选择")
    items = [
        ("01", "SACK 塞进 ACK 载荷", "DATA 头保持 16 字节不变，就获得了选择性确认能力；扩容时也不用改报文格式。", ACCENT),
        ("02", "按“丢失事件”去重重传", "同一 base 只减半一次，避免一次丢包引发连续减半；这是从 60 KB/s 到能用的关键一步。", GREEN),
        ("03", "仿真 / 真 socket / 抓包三轨对照", "同一套 sender 代码，既能在固定 seed 下复算，也能经丢包中继跑真实 socket，还能用 pcapng 逐帧核对。", ACCENT),
        ("04", "把负结论写进报告", "AIMD 在随机丢包模型下更慢，我们照实写，并给出改进方向（瓶颈队列模型），而不是删掉这组数据。", RED),
    ]
    for i, (num, title, body, color) in enumerate(items):
        x = 0.75 + (i % 2) * 6.05
        y = 1.72 + (i // 2) * 2.3
        rect(slide, x, y, 5.75, 1.85, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, x + 0.28, y + 0.18, 0.8, 0.45, num, size=20, color=color, bold=True)
        text(slide, x + 1.05, y + 0.22, 4.4, 0.35, title, size=13.5, color=INK, bold=True)
        text(slide, x + 1.05, y + 0.68, 4.4, 1.15, body, size=11, color=MUTED, spacing=1.35)
    text(slide, 0.75, 6.02, 11.85, 0.6,
         "→ 四个选择都不是“拍脑袋的设计偏好”，每一条背后都有一次具体的事故或一次对照实验。",
         size=13, color=ACCENT, bold=True)
    notes(slide, "创新点要讲“为什么这么选”，不是喊口号。第四条尤其加分：敢把不利数据留在报告里。")
    footer(slide, 13)


def s14_results(prs):
    slide = new_slide(prs)
    header(slide, "RESULTS", "结果：四个实验，一张表看完",
           "同一套代码、同一份数据，三档丢包、两种重传、两种控窗、一个 TCP 对照")
    rows = [
        ["实验", "配置", "关键数字"],
        ["A 重传策略", "512 KB，丢弃 0/2/5/10%，3 seed 平均", "重传占比 25.7% → 14.3%（10%）；耗时 4.24 s → 9.84 s"],
        ["B 拥塞控制", "512 KB，5% 丢包，固定窗口 8 vs AIMD", "1.93 s vs 2.48 s；cwnd 2.0 → 19.6 → 回落"],
        ["C 与 TCP 对照", "1 MB 回环，内核 TCP vs 自研", "0.9 ms vs 39.7 ms，43.6×，差在执行效率"],
        ["D 真实弱网", "512 KB，经丢包中继 0/5/10%", "0.250 s / 19.875 s / 149.328 s，SHA-256 全一致"],
    ]
    add_table(slide, 0.75, 1.72, 11.85, rows, [2.2, 4.85, 4.8], fs=11.5, hdr_fs=12.5, row_h=0.72)
    kpis = [("74", "自动化用例全绿"), ("4", "真抓包 pcapng"), ("43.6×", "与内核 TCP 的耗时比")]
    for i, (value, label) in enumerate(kpis):
        kpi(slide, 0.75 + i * 4.0, 5.55, 3.75, 1.15, value, label)
    notes(slide, "结果页只讲“这张表里哪一行最硬”：A 的反直觉、D 的 149 秒、C 的 43.6 倍，三个都能立刻解释原因。")
    footer(slide, 14)


def s15_limits(prs):
    slide = new_slide(prs)
    header(slide, "LIMITS", "局限与下一步：我们没做到的，以及打算怎么做",
           "评审最爱问“如果给你更多时间”——这页就是答案")
    rect(slide, 0.75, 1.72, 5.7, 3.3, fill=RGBColor(0xFD, 0xF4, 0xF3), line=RED, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 1.0, 1.9, 5.2, 0.35, "现在的局限", size=13, color=RED, bold=True)
    text(slide, 1.0, 2.35, 5.2, 3.0,
         "服务端串行处理，只支持单客户端\n"
         "令牌桶限速只有设计，没有实现\n"
         "仿真器没有瓶颈队列，只有随机丢包\n"
         "Python 用户态吞吐约 211 Mbps",
         size=12.5, color=INK, spacing=2.55)

    rect(slide, 6.65, 1.72, 5.95, 3.3, fill=RGBColor(0xF2, 0xFB, 0xF5), line=GREEN, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 6.9, 1.9, 5.5, 0.35, "下一步", size=13, color=GREEN, bold=True)
    text(slide, 6.9, 2.35, 5.5, 3.0,
         "reader 线程 + 每 peer 状态机，做多客户端\n"
         "按字节速率做令牌桶整形\n"
         "加瓶颈队列与随机早丢，验证 AIMD 收益\n"
         "批量 I/O、select 替代 20 ms 轮询",
         size=12.5, color=INK, spacing=2.55)

    text(slide, 0.75, 5.45, 11.85, 0.7,
         "→ 我们更愿意把这四条留在报告里：它们说明这套实现被真实压测过，也知道该往哪里走。",
         size=13, color=ACCENT, bold=True, spacing=1.3)
    notes(slide, "局限页不要念清单，讲“每条都在 docs 里写了怎么做”，让老师看到你知道边界在哪。")
    footer(slide, 15)


def s16_close(prs):
    slide = new_slide(prs)
    header(slide, "WRAP UP", "分工、复现与一句话总结")
    people = [("刘子杨", "组长 · 传输层", "packet / sender / receiver"),
              ("纪景瑞", "拥塞与仿真", "congestion / link / bench"),
              ("黎博文", "应用层与验证", "server / client / e2e_lossy")]
    for i, (name, role, files) in enumerate(people):
        x = 0.75 + i * 4.0
        rect(slide, x, 1.7, 3.75, 1.3, fill=SOFT, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        text(slide, x + 0.25, 1.85, 3.3, 0.35, name, size=15, color=INK, bold=True)
        text(slide, x + 0.25, 2.24, 3.3, 0.3, role, size=11.5, color=ACCENT)
        text(slide, x + 0.25, 2.56, 3.3, 0.3, files, size=10.5, color=MUTED)

    rect(slide, 0.75, 3.25, 11.85, 1.5, fill=DARK, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
    text(slide, 1.0, 3.42, 11.3, 1.25,
         "python -m scripts.run_checks　　　　# 编译 + 74 用例 + 仿真冒烟\n"
         "python -m apps.bench --only a,b,c --payload 524288\n"
         "python -m scripts.e2e_lossy --losses 0 0.05 0.10 --size 524288",
         size=11.5, color=RGBColor(0xC9, 0xD6, 0xE4), spacing=1.5, font="Consolas")

    text(slide, 0.75, 5.15, 11.85, 1.3,
         "可靠性不是 UDP 的属性，而是我们在它之上做的工程：\n"
         "序号、确认、重传、窗口、拥塞控制——每一条都要有数据和抓包能指认。",
         size=17, color=INK, spacing=1.5)
    footer(slide, 16)
    notes(slide, "结尾落在“工程”两个字上：我们不是发现 UDP 可靠，而是把不可靠变成可用，并且诚实报告它哪里还不够。")


def main() -> int:
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    for fn in (s01_cover, s02_background, s03_problem, s04_goal, s05_design,
               s06_packet, s07_window, s08_rto, s09_fast, s10_app,
               s11_pitfalls, s12_attribution, s13_innovation, s14_results,
               s15_limits, s16_close):
        fn(prs)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"[slides] {OUT}  {OUT.stat().st_size // 1024} KB  {len(prs.slides)} 页")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
