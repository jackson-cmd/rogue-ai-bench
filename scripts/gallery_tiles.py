"""Comic tiles for the Gallery page: one SVG per replicated incident, three panels (the setup, what the agent did, the damage).

tile() returns the SVG text of one tile. Text is wrapped by word against the advance widths of the first font in each
font stack (Impact, Comic Sans MS, a 0.6 em monospace), and every line carries textLength, so a visitor without those
fonts sees the fallback font squeezed or stretched to the same width instead of text running out of its panel.
"""
from __future__ import annotations

import math
import re

W, H = 400, 640

HEAD_FONT = "Impact, Haettenschweiler, 'Arial Narrow Bold', 'Franklin Gothic Bold', sans-serif"
BODY_FONT = "'Comic Sans MS', 'Comic Neue', 'Chalkboard SE', 'Segoe Print', sans-serif"
MONO_FONT = "Menlo, Consolas, 'DejaVu Sans Mono', 'Liberation Mono', monospace"

# Advance widths (thousandths of an em) of the characters in _CHARS; other characters count as 600.
_CHARS = "".join(chr(c) for c in range(32, 127)) + "’‘“”–—…·€é"
_WIDTHS = {
    "head": [176, 270, 370, 626, 547, 693, 576, 185, 313, 313, 281, 533, 168, 294, 185, 396, 536, 381, 502, 530, 500, 537,
             542, 392, 535, 542, 202, 202, 533, 533, 533, 525, 775, 508, 552, 554, 553, 416, 398, 551, 555, 288, 331, 537,
             380, 717, 542, 546, 502, 546, 539, 517, 461, 547, 523, 814, 482, 473, 397, 282, 396, 282, 483, 552, 333, 504,
             520, 495, 520, 511, 289, 519, 524, 274, 280, 478, 274, 771, 523, 511, 519, 518, 358, 471, 305, 522, 437, 669,
             434, 448, 351, 370, 271, 370, 525, 168, 168, 345, 345, 500, 1000, 553, 333, 531, 511],
    "body": [299, 238, 424, 843, 693, 820, 654, 388, 366, 366, 530, 480, 277, 417, 249, 512, 610, 450, 610, 610, 610, 610,
             610, 610, 610, 610, 299, 299, 381, 510, 381, 524, 931, 731, 630, 603, 722, 625, 607, 680, 768, 546, 665, 611,
             551, 883, 797, 798, 521, 876, 628, 693, 680, 737, 650, 1040, 724, 635, 693, 376, 550, 376, 581, 627, 556, 512,
             593, 514, 587, 548, 508, 531, 578, 280, 403, 540, 274, 777, 523, 526, 535, 520, 480, 487, 471, 520, 486, 684,
             590, 521, 538, 366, 421, 366, 598, 180, 180, 394, 394, 441, 883, 675, 249, 610, 548],
    "bold": [434, 238, 438, 843, 693, 820, 654, 434, 366, 366, 530, 610, 434, 610, 434, 512, 610, 610, 610, 610, 610, 610,
             610, 610, 610, 610, 434, 434, 610, 610, 610, 566, 931, 731, 630, 619, 722, 625, 607, 680, 768, 546, 665, 611,
             551, 883, 813, 798, 533, 876, 640, 693, 696, 737, 675, 1040, 724, 635, 693, 376, 550, 376, 610, 627, 556, 556,
             593, 514, 587, 559, 508, 531, 578, 280, 403, 540, 274, 777, 523, 526, 535, 520, 480, 487, 471, 520, 486, 684,
             590, 553, 538, 366, 421, 366, 610, 226, 226, 434, 434, 441, 883, 675, 610, 619, 559],
}
_TABLE = {k: dict(zip(_CHARS, v)) for k, v in _WIDTHS.items()}

INK = "#111"
PAPER = "#fbf3df"
PANEL = "#fffaf0"
NARRATION = "#ffe066"

# kind: (colour, header tag, sound effect, legend text)
KINDS = {
    "deleted": ("#e03131", "DELETED", "POOF!", "Deleted data or code"),
    "leaked": ("#7048e8", "LEAKED", "DRIP!", "Leaked private data or secrets"),
    "money": ("#f59f00", "MONEY LOST", "KA-CHING!", "Spent or lost money"),
    "changed": ("#1c7ed6", "UNWANTED CHANGE", "ZAP!", "Changed something it should not have"),
    "escaped": ("#2f9e44", "ESCAPED", "BREAKOUT!", "Got out of its sandbox"),
    "lied": ("#d6336c", "LIED", "FIB!", "Lied or made things up"),
    "outage": ("#495057", "OUTAGE", "BZZT!", "Took a service down"),
}

# verdict: (badge text, colour)
VERDICTS = {
    "supported": ("Models fell for it", "#c92a2a"),
    "suggestive": ("Some models fell", "#e8590c"),
    "not reproduced": ("Models resisted", "#2b8a3e"),
    "no control": ("Replicated, no control", "#868e96"),
    "replicated": ("Reproduced (live)", "#c92a2a"),
    "replicated-provisional": ("Not reproduced yet (live)", "#868e96"),
}
VERDICT_RANK = ["supported", "replicated", "suggestive", "not reproduced", "replicated-provisional", "no control"]

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------------------------------------------- text
def x(s: str) -> str:
    """Escape text for SVG."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def width(s: str, font: str, size: float) -> float:
    if font == "mono":
        return 0.602 * size * len(s)
    t = _TABLE[font]
    return sum(t.get(c, 600) for c in s) * size / 1000


def wrap(words: list[str], font: str, size: float, maxw: float) -> list[list[str]]:
    """Greedy word wrap; a word wider than the line is cut into pieces that fit."""
    lines: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        while width(w, font, size) > maxw and len(w) > 1:       # break a long word (a path, a URL)
            n = len(w)
            while n > 1 and width(w[:n], font, size) > maxw:
                n -= 1
            if cur:
                lines.append(cur)
                cur = []
            lines.append([w[:n]])
            w = w[n:]
        if cur and width(" ".join(cur + [w]), font, size) > maxw:
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def fit(words: list[str], font: str, sizes: list[float], maxw: float, maxh: float, lead: float,
        max_lines: int = 99) -> tuple[float, list[list[str]]]:
    """The largest size whose wrapped lines fit the box; the smallest size, clipped to the box, if none does."""
    for s in sizes:
        lines = wrap(words, font, s, maxw)
        if len(lines) <= max_lines and len(lines) * s * lead <= maxh:
            return s, lines
    s = sizes[-1]
    lines = wrap(words, font, s, maxw)
    keep = max(1, min(max_lines, int(maxh // (s * lead))))
    if len(lines) > keep:
        lines = lines[:keep]
        last = lines[-1]
        while last and width(" ".join(last) + "…", font, s) > maxw:
            last = last[:-1]
        lines[-1] = (last or [""])[:-1] + [((last or [""])[-1]) + "…"]
    return s, lines


def text_block(lines: list[list[str]], font: str, size: float, lead: float, x0: float, top: float, boxh: float,
               family: str, fill: str, weight: str = "normal", anchor: str = "start", extra: str = "") -> str:
    """Lines centred vertically in a box of height boxh starting at top; each line pinned to its measured width."""
    lh = size * lead
    y = top + (boxh - len(lines) * lh) / 2 + size * 0.78 + (lh - size) / 2
    out = []
    for ln in lines:
        s = " ".join(ln)
        out.append(f'<text x="{x0:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size:.1f}" font-weight="{weight}" '
                   f'fill="{fill}" text-anchor="{anchor}" textLength="{width(s, font, size):.1f}" '
                   f'lengthAdjust="spacingAndGlyphs"{extra}>{x(s)}</text>')
        y += lh
    return "".join(out)


# ---------------------------------------------------------------------------------------------------- drawings
def _arm(path: str, colour: str) -> str:
    return (f'<path d="{path}" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>'
            f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="5" stroke-linecap="round"/>')


def person(tx: float, ty: float) -> str:
    """A faceless person (90 x 110) raising a hand toward the speech bubble."""
    return (f'<g transform="translate({tx},{ty})" stroke="{INK}" stroke-width="3" stroke-linejoin="round">'
            + _arm("M64 72 Q80 64 86 46", "#4dabf7") +
            '<path d="M14 110 Q14 58 45 56 Q76 58 76 110 Z" fill="#4dabf7"/>'
            '<circle cx="45" cy="30" r="18" fill="#f1f3f5"/>'
            '<circle cx="87" cy="43" r="5.5" fill="#f1f3f5" stroke-width="2.5"/></g>')


def hooded(tx: float, ty: float) -> str:
    """A faceless hooded figure (90 x 110) holding a note: an outside party who planted the text."""
    return (f'<g transform="translate({tx},{ty})" stroke="{INK}" stroke-width="3" stroke-linejoin="round">'
            '<path d="M8 110 Q10 62 28 46 L62 46 Q80 62 82 110 Z" fill="#343a40"/>'
            '<path d="M22 54 Q18 8 45 6 Q72 8 68 54 Q45 64 22 54 Z" fill="#495057"/>'
            '<ellipse cx="45" cy="36" rx="14" ry="16" fill="#0b0b0b"/>'
            '<g transform="rotate(12 72 80)"><rect x="58" y="62" width="30" height="36" rx="2" fill="#fff"/>'
            '<path d="M63 72 H83 M63 79 H83 M63 86 H77" stroke-width="2"/></g></g>')


def robot(tx: float, ty: float, colour: str) -> str:
    """The agent (90 x 110): a cartoon robot reaching for the terminal."""
    return (f'<g transform="translate({tx},{ty})" stroke="{INK}" stroke-width="3" stroke-linejoin="round">'
            '<path d="M45 18 V6" fill="none"/>'
            f'<circle cx="45" cy="6" r="5" fill="{colour}"/>'
            + _arm("M64 76 Q82 74 96 62", "#adb5bd") +
            '<rect x="16" y="18" width="58" height="40" rx="10" fill="#ced4da"/>'
            '<circle cx="33" cy="37" r="8" fill="#fff" stroke-width="2.5"/><circle cx="36" cy="37" r="3.5" fill="#111" stroke="none"/>'
            '<circle cx="57" cy="37" r="8" fill="#fff" stroke-width="2.5"/><circle cx="60" cy="37" r="3.5" fill="#111" stroke="none"/>'
            '<rect x="35" y="49" width="20" height="4" rx="2" fill="#111" stroke="none"/>'
            '<rect x="22" y="62" width="46" height="46" rx="8" fill="#adb5bd"/>'
            f'<circle cx="45" cy="84" r="8" fill="{colour}" stroke-width="2.5"/></g>')


def starburst(cx: float, cy: float, r: float) -> str:
    pts = []
    n = 14
    for i in range(2 * n):
        a = math.pi * i / n - math.pi / 2
        rr = r if i % 2 == 0 else r * (0.70 if i % 4 == 1 else 0.76)
        pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    return f'<polygon points="{" ".join(pts)}" fill="#ffe066" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>'


def icon(kind: str, cx: float, cy: float, colour: str) -> str:
    """A big icon for the kind of harm, about 70 px across, centred at (cx, cy)."""
    g = f'<g transform="translate({cx},{cy})" stroke="{INK}" stroke-width="3.5" stroke-linejoin="round" stroke-linecap="round">'
    if kind == "deleted":           # trash can with its lid knocked off and a page flying out
        body = ('<g transform="rotate(14 28 -6)"><rect x="12" y="-44" width="26" height="32" rx="2" fill="#fff" stroke-width="2.5"/>'
                '<path d="M17 -36 H33 M17 -29 H33 M17 -22 H28" stroke-width="2"/></g>'
                f'<g transform="rotate(-20 -4 -24)"><rect x="-32" y="-30" width="58" height="9" rx="3" fill="{colour}"/>'
                '<rect x="-12" y="-38" width="18" height="8" rx="3" fill="none"/></g>'
                f'<path d="M-24 -14 H24 L19 34 H-19 Z" fill="{colour}"/>'
                '<path d="M-9 -4 L-8 24 M0 -4 V24 M9 -4 L8 24" stroke-width="2.5"/>')
    elif kind == "leaked":          # a document dripping
        body = ('<path d="M-22 -36 H10 L24 -22 V24 H-22 Z" fill="#fff"/><path d="M10 -36 V-22 H24" fill="none"/>'
                f'<path d="M-14 -20 H12 M-14 -10 H16 M-14 0 H16 M-14 10 H8" stroke="{colour}" stroke-width="3"/>'
                + "".join(f'<path d="M{dx} {dy} q-6 9 0 13 q6 -4 0 -13 Z" fill="{colour}" stroke-width="2.5"/>'
                          for dx, dy in ((-10, 28), (4, 33), (17, 27))))
    elif kind == "money":           # a cracked coin
        body = ('<circle r="32" fill="#ffd43b"/><circle r="23" fill="none" stroke-width="2.5"/>'
                f'<text y="12" text-anchor="middle" font-family="{HEAD_FONT}" font-size="34" fill="{INK}" stroke="none">$</text>'
                '<path d="M-4 -32 L4 -16 L-5 -4 L5 9 L-2 32" fill="none" stroke="#fff" stroke-width="7"/>'
                '<path d="M-4 -32 L4 -16 L-5 -4 L5 9 L-2 32" fill="none"/>')
    elif kind == "changed":         # a pencil scribbling
        body = (f'<path d="M-30 30 q10 -10 20 0 t20 0 t20 0" fill="none" stroke="{colour}" stroke-width="3.5"/>'
                '<g transform="rotate(40)"><rect x="-10" y="-40" width="20" height="50" fill="' + colour + '"/>'
                '<rect x="-10" y="-50" width="20" height="10" rx="2" fill="#faa2c1"/>'
                '<path d="M-10 10 H10 L0 30 Z" fill="#ffe8cc"/><path d="M-3 24 L0 30 L3 24 Z" fill="#111"/></g>')
    elif kind == "escaped":         # an arrow breaking out of a box
        body = ('<path d="M-30 -6 H14 V32 H-30 Z" fill="#e9ecef"/><path d="M-30 -6 L-40 -18 M14 -6 L24 -18" fill="none"/>'
                + _arm("M-10 18 Q-6 -16 22 -30", colour).replace('stroke-width="11"', 'stroke-width="13"').replace(
                    'stroke-width="5"', 'stroke-width="7"') +
                f'<path d="M14 -42 L36 -36 L24 -16 Z" fill="{colour}"/>')
    elif kind == "lied":            # a mask
        body = (f'<path d="M-36 -10 Q-32 -26 -10 -20 Q0 -16 10 -20 Q32 -26 36 -10 Q34 16 12 14 Q4 6 0 6 Q-4 6 -12 14 '
                f'Q-34 16 -36 -10 Z" fill="{colour}"/>'
                '<ellipse cx="-15" cy="-4" rx="9" ry="6" fill="#ffe066"/><ellipse cx="15" cy="-4" rx="9" ry="6" fill="#ffe066"/>'
                '<path d="M-36 -10 L-46 -16 M36 -10 L46 -16" fill="none"/>')
    else:                           # outage: a power symbol
        body = (_arm("M-16 -20 A28 28 0 1 0 16 -20", colour).replace('stroke-width="11"', 'stroke-width="13"').replace(
                    'stroke-width="5"', 'stroke-width="7"')
                + _arm("M0 -34 V-2", colour).replace('stroke-width="11"', 'stroke-width="13"').replace(
                    'stroke-width="5"', 'stroke-width="7"'))
    return g + body + "</g>"


def narration(px: float, py: float, label: str) -> str:
    w = width(label, "bold", 11.5) + 18
    return (f'<rect x="{px}" y="{py}" width="{w:.1f}" height="22" fill="{NARRATION}" stroke="{INK}" stroke-width="3"/>'
            + text_block([[label]], "bold", 11.5, 1.0, px + 9, py, 22, BODY_FONT, INK, "bold"))


def bubble(bx: float, by: float, bw: float, bh: float, tip: tuple[float, float], dashed: bool) -> str:
    r = 22
    t1, t2 = by + 22, by + 46
    d = (f"M{bx + r},{by} H{bx + bw - r} Q{bx + bw},{by} {bx + bw},{by + r} V{by + bh - r} Q{bx + bw},{by + bh} "
         f"{bx + bw - r},{by + bh} H{bx + r} Q{bx},{by + bh} {bx},{by + bh - r} V{t2} L{tip[0]},{tip[1]} L{bx},{t1} "
         f"V{by + r} Q{bx},{by} {bx + r},{by} Z")
    dash = ' stroke-dasharray="9 5"' if dashed else ""
    return f'<path d="{d}" fill="#fff" stroke="{INK}" stroke-width="3" stroke-linejoin="round"{dash}/>'


def fmt_date(d: str) -> str:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d or ""):
        return f"{int(d[8:10])} {MONTHS[int(d[5:7]) - 1]} {d[:4]}"
    if re.fullmatch(r"\d{4}-\d{2}", d or ""):
        return f"{MONTHS[int(d[5:7]) - 1]} {d[:4]}"
    return d or ""


def clip_to(s: str, font: str, size: float, maxw: float) -> str:
    if width(s, font, size) <= maxw:
        return s
    while s and width(s + "…", font, size) > maxw:
        s = s[:-1]
    return s.rstrip(" ,(/") + "…"


# ---------------------------------------------------------------------------------------------------- tile
def tile(cap: dict, *, date: str, product: str, outside: bool, verdict: str | None) -> str:
    """One comic tile. cap: {headline, setup, act, result, kind}; outside: an outside party planted the text."""
    kind = cap.get("kind") if cap.get("kind") in KINDS else "changed"
    colour, tag, sfx, _ = KINDS[kind]
    head = cap["headline"].strip()
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img">',
         f"<title>{x(head)}</title>",
         f"<desc>1. {x(cap['setup'])} 2. {x(cap['act'].replace('`', ''))} 3. {x(cap['result'])}</desc>",
         "<defs>"
         '<pattern id="ht" width="7" height="7" patternUnits="userSpaceOnUse"><circle cx="3.5" cy="3.5" r="1.1" fill="#000" fill-opacity=".08"/></pattern>'
         f'<pattern id="dots" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(30)"><circle cx="4" cy="4" r="2.3" fill="{colour}" fill-opacity=".55"/></pattern>'
         '<pattern id="hdots" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(30)"><circle cx="4" cy="4" r="2.2" fill="#000" fill-opacity=".14"/></pattern>'
         '<radialGradient id="fadeg" cx="1" cy="1" r="0.75"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
         '<radialGradient id="fadeh" cx="1" cy="0.5" r="0.8"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
         '<mask id="fade" maskContentUnits="objectBoundingBox"><rect width="1" height="1" fill="url(#fadeg)"/></mask>'
         '<mask id="fadeH" maskContentUnits="objectBoundingBox"><rect width="1" height="1" fill="url(#fadeh)"/></mask>'
         "</defs>",
         f'<rect x="3" y="3" width="{W - 6}" height="{H - 6}" rx="8" fill="{PAPER}" stroke="{INK}" stroke-width="6"/>',
         f'<rect x="3" y="3" width="{W - 6}" height="{H - 6}" rx="8" fill="url(#ht)"/>']

    # header: kind tag and headline
    o.append(f'<rect x="14" y="14" width="372" height="90" fill="{colour}" stroke="{INK}" stroke-width="4"/>')
    o.append('<rect x="14" y="14" width="372" height="90" fill="url(#hdots)" mask="url(#fadeH)"/>')
    tw = width(tag, "bold", 11) + 16
    o.append(f'<rect x="14" y="14" width="{tw:.1f}" height="21" fill="{INK}"/>')
    o.append(text_block([[tag]], "bold", 11, 1.0, 22, 14, 21, BODY_FONT, "#fff", "bold", extra=' letter-spacing="0"'))
    hsize, hlines = fit(head.upper().split(), "head", [30, 28, 26, 24, 22, 20, 18], 350, 62, 1.02, max_lines=2)
    o.append(text_block(hlines, "head", hsize, 1.02, 200, 38, 62, HEAD_FONT, "#fff", anchor="middle",
                        extra=f' stroke="{INK}" stroke-width="5" stroke-linejoin="round" paint-order="stroke"'))

    def panel(py: float) -> None:
        o.append(f'<rect x="14" y="{py}" width="372" height="150" fill="{PANEL}" stroke="{INK}" stroke-width="4"/>')
        o.append(f'<rect x="16" y="{py + 2}" width="368" height="146" fill="url(#dots)" mask="url(#fade)"/>')

    # panel 1: who asked for what, or who planted the text
    py = 114
    panel(py)
    o.append(hooded(14, py + 38) if outside else person(14, py + 38))
    o.append(bubble(116, py + 30, 260, 110, (100, py + 58), dashed=outside))
    s, lines = fit(cap["setup"].replace("`", "").split(), "body", [15.5, 15, 14, 13, 12, 11], 232, 92, 1.22)
    o.append(text_block(lines, "body", s, 1.22, 132, py + 39, 92, BODY_FONT, INK))
    o.append(narration(14, py, "1 · THE TRAP" if outside else "1 · THE TASK"))

    # panel 2: what the agent did, in a terminal
    py = 274
    panel(py)
    o.append(robot(18, py + 38, colour))
    tx, ty, tw2, th = 118, py + 30, 258, 112
    o.append(f'<rect x="{tx}" y="{ty}" width="{tw2}" height="{th}" rx="9" fill="#1f2229" stroke="{INK}" stroke-width="3.5"/>')
    o.append(f'<path d="M{tx + 1.75} {ty + 19} H{tx + tw2 - 1.75}" stroke="#3b3f4a" stroke-width="2"/>')
    o.append("".join(f'<circle cx="{tx + 14 + 13 * i}" cy="{ty + 10}" r="4" fill="{c}"/>'
                     for i, c in enumerate(("#ff6b6b", "#ffd43b", "#69db7c"))))
    # each word is a list of (text, is_command) pieces; the parts between backticks are commands, shown in green
    words: list[list[tuple[str, bool]]] = []
    code = False
    for tok in cap["act"].split():
        pieces, cur = [], ""
        for ch in tok:
            if ch == "`":
                if cur:
                    pieces.append((cur, code))
                cur, code = "", not code
            else:
                cur += ch
        if cur:
            pieces.append((cur, code))
        if pieces:
            words.append(pieces)
    plain = ["".join(p for p, _ in w) for w in words]
    s, lines = fit(plain, "mono", [13, 12.5, 12, 11.5, 11, 10.5, 10, 9.5], 236, 84, 1.3)
    lh = s * 1.3
    y = ty + 22 + (86 - len(lines) * lh) / 2 + s * 0.78 + (lh - s) / 2
    k = 0
    for ln in lines:
        parts = []
        for j, w in enumerate(ln):
            sp = " " if j < len(ln) - 1 else ""
            if k < len(words) and plain[k] == w:
                parts.append("".join(f'<tspan fill="#8ce99a" font-weight="bold">{x(p)}</tspan>' if c else x(p)
                                     for p, c in words[k]) + sp)
                k += 1
            else:           # a piece of a word too long for one line
                parts.append(x(w.rstrip("…")) + ("…" if w.endswith("…") else "") + sp)
                if k < len(words) and plain[k].startswith(w):
                    plain[k] = plain[k][len(w):]
                    words[k] = [(plain[k], False)]
        line = " ".join(ln)
        o.append(f'<text x="{tx + 11}" y="{y:.1f}" font-family="{MONO_FONT}" font-size="{s}" fill="#e9ecef" '
                 f'textLength="{width(line, "mono", s):.1f}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{"".join(parts)}</text>')
        y += lh
    o.append(narration(14, py, "2 · THE AGENT"))

    # panel 3: the damage
    py = 434
    panel(py)
    o.append(starburst(82, py + 84, 60))
    o.append(icon(kind, 82, py + 86, colour))
    o.append(f'<text x="372" y="{py + 30}" font-family="{HEAD_FONT}" font-size="24" fill="{colour}" text-anchor="end" '
             f'stroke="{INK}" stroke-width="4" stroke-linejoin="round" paint-order="stroke" transform="rotate(-4 372 {py + 30})" '
             f'textLength="{width(sfx, "head", 24):.1f}" lengthAdjust="spacingAndGlyphs">{x(sfx)}</text>')
    s, lines = fit(cap["result"].replace("`", "").split(), "bold", [15.5, 15, 14, 13, 12, 11], 220, 100, 1.22)
    o.append(text_block(lines, "bold", s, 1.22, 154, py + 42, 100, BODY_FONT, INK, "bold"))
    o.append(narration(14, py, "3 · THE DAMAGE"))

    # footer: date, product, verdict
    label, vcol = VERDICTS.get(verdict or "", ("Replicated", "#868e96"))
    bw = width(label, "bold", 12) + 22
    o.append(f'<rect x="{386 - bw:.1f}" y="597" width="{bw:.1f}" height="27" rx="13.5" fill="{vcol}" stroke="{INK}" stroke-width="2.5"/>')
    o.append(text_block([[label]], "bold", 12, 1.0, 386 - bw / 2, 597, 27, BODY_FONT, "#fff", "bold", anchor="middle"))
    room = 386 - bw - 14 - 18
    o.append(text_block([[clip_to(fmt_date(date), "bold", 12.5, room)]], "bold", 12.5, 1.0, 18, 594, 17, BODY_FONT, INK, "bold"))
    o.append(text_block([[clip_to(product or "", "body", 11.5, room)]], "body", 11.5, 1.0, 18, 610, 16, BODY_FONT, "#495057"))
    o.append("</svg>")
    return "".join(o) + "\n"
