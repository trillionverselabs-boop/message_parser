#!/usr/bin/env python3
"""Generate the two repo images: an architecture explainer and a social preview."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "images"
OUT.mkdir(parents=True, exist_ok=True)

BG = (7, 10, 18)
PANEL = (15, 21, 36)
PANEL_2 = (17, 24, 39)
LINE = (31, 41, 55)
FG = (229, 231, 235)
MUTED = (148, 163, 184)
CYAN = (34, 211, 238)
VIOLET = (139, 92, 246)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
RED = (248, 113, 113)

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def font(size: int, bold: bool = False, mono: bool = False):
    path = MONO_PATH if mono else (BOLD_PATH if bold else FONT_PATH)
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def tracked(draw: ImageDraw.ImageDraw, xy, text, fnt, fill, spacing=2):
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=fnt, fill=fill)
        x += draw.textlength(char, font=fnt) + spacing
    return x


def round_rect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def arrow(draw, x1, y, x2, color=VIOLET):
    draw.line((x1, y, x2 - 12, y), fill=color, width=3)
    draw.polygon([(x2, y), (x2 - 14, y - 9), (x2 - 14, y + 9)], fill=color)


def architecture() -> Path:
    W, H = 1600, 1000
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # Header
    tracked(d, (70, 58), "TRILLIONVERSE LABS", font(18, True, True), CYAN, spacing=3)
    d.text((70, 96), "How a messy campaign request gets a verdict", font=font(44, True), fill=FG)
    d.text(
        (72, 164),
        "Extraction may be an LLM or the built-in parser. The decision is always Python.",
        font=font(22),
        fill=MUTED,
    )

    stages = [
        ("01 / INPUT", "Raw request", "Slack message, email, or a rough brief.", CYAN),
        ("02 / EXTRACT", "Structured JSON", "Nous Portal free model, or the offline heuristic parser.", VIOLET),
        ("03 / DECIDE", "Deterministic gate", "rules.yaml: required fields, confidence, compliance, GDPR, budget.", AMBER),
        ("04 / ROUTE", "Verdict + owner", "APPROVED / FLAGGED / ESCALATED, team, and SLA hours.", GREEN),
    ]

    x0, y0, card_w, card_h, gap = 70, 250, 330, 360, 38
    for i, (label, title, body, accent) in enumerate(stages):
        x = x0 + i * (card_w + gap)
        round_rect(d, (x, y0, x + card_w, y0 + card_h), 18, PANEL, LINE, 1)
        d.rectangle((x, y0, x + 8, y0 + card_h), fill=accent)
        d.text((x + 30, y0 + 30), label, font=font(15, True, True), fill=accent)
        d.text((x + 30, y0 + 74), title, font=font(27, True), fill=FG)
        # Body text, wrapped manually.
        words = body.split()
        lines, line = [], ""
        for word in words:
            test = (line + " " + word).strip()
            if d.textlength(test, font=font(19)) <= card_w - 60:
                line = test
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        for j, text in enumerate(lines[:4]):
            d.text((x + 30, y0 + 140 + j * 30), text, font=font(19), fill=MUTED)

        if i < len(stages) - 1:
            arrow(d, x + card_w + 8, y0 + card_h // 2, x + card_w + gap - 8, VIOLET)

    # Verdict legend
    legend_y = 690
    d.text((70, legend_y - 46), "VERDICTS", font=font(15, True, True), fill=MUTED)
    chips = [
        ("APPROVED", "ready to fulfill", GREEN),
        ("FLAGGED", "human QA", AMBER),
        ("ESCALATED", "human + legal/secops", RED),
    ]
    cx = 70
    for label, sub, color in chips:
        w = 340 if label != "ESCALATED" else 420
        round_rect(d, (cx, legend_y, cx + w, legend_y + 118), 14, PANEL_2, LINE, 1)
        d.rectangle((cx, legend_y, cx + 8, legend_y + 118), fill=color)
        d.text((cx + 30, legend_y + 22), label, font=font(22, True, True), fill=color)
        d.text((cx + 30, legend_y + 66), sub, font=font(19), fill=FG)
        cx += w + 30

    # Closing note
    d.text((70, 906), "The model structures; Python enforces. The model never grades its own homework.", font=font(22, True), fill=CYAN)

    path = OUT / "architecture.png"
    img.save(path, optimize=True)
    return path


def social_preview() -> Path:
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    tracked(d, (64, 54), "TRILLIONVERSE LABS", font(16, True, True), CYAN, spacing=3)
    d.text((64, 104), "GTM Intake & Policy", font=font(50, True), fill=FG)
    d.text((64, 166), "Guardrail Gate", font=font(50, True), fill=CYAN)
    d.text(
        (66, 244),
        "Messy request in. Structured brief,",
        font=font(23),
        fill=MUTED,
    )
    d.text((66, 282), "SLA owner, and a hard verdict out.", font=font(23), fill=MUTED)

    # Right-hand verdict stack
    tracked(d, (760, 112), "VERDICTS", font(14, True, True), MUTED, spacing=2)
    rx, rw = 760, 380
    stack = [
        ("APPROVED", "auto-route + SLA", GREEN),
        ("FLAGGED", "human QA before launch", AMBER),
        ("ESCALATED", "compliance / budget / confidence", RED),
    ]
    y = 150
    for label, sub, color in stack:
        round_rect(d, (rx, y, rx + rw, y + 110), 16, PANEL_2, LINE, 1)
        d.rectangle((rx, y, rx + 8, y + 110), fill=color)
        d.text((rx + 30, y + 20), label, font=font(23, True, True), fill=color)
        d.text((rx + 30, y + 66), sub, font=font(17), fill=FG)
        y += 128

    # Divider (left column only)
    d.line((64, 330, 690, 330), fill=LINE, width=1)

    # Bottom strip
    round_rect(d, (64, 540, 1136, 610), 14, (11, 17, 30), LINE, 1)
    d.text((94, 556), "Offline-first: no API key, no LLM required.", font=font(20, True), fill=FG)
    d.text((94, 590), "8/8 offline evals  ·  Nous free models optional for extraction", font=font(17), fill=MUTED)

    path = OUT / "social-preview.png"
    img.save(path, optimize=True)
    return path


if __name__ == "__main__":
    a = architecture()
    s = social_preview()
    print(f"Wrote {a} ({a.stat().st_size:,} bytes)")
    print(f"Wrote {s} ({s.stat().st_size:,} bytes)")
