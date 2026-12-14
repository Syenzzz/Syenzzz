"""Build the neofetch-style GitHub profile card SVGs (dark_mode.svg / light_mode.svg).

Regenerated from scratch on every run using:
  - assets/ascii-art-dark.txt  (dark theme portrait)
  - assets/ascii-art-light.txt (light theme portrait)
  - cache/stats.json           (written by tools/fetch_stats.py)

Usage:
    python tools/build_card.py
"""

from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASCII_SRC_DARK = ROOT / "assets" / "ascii-art-dark.txt"
ASCII_SRC_LIGHT = ROOT / "assets" / "ascii-art-light.txt"
STATS_SRC = ROOT / "cache" / "stats.json"

# Annual cycle anchor (Jan 1) for Uptime ("X months, X days").
CYCLE_MONTH = 1
CYCLE_DAY = 1

# --- Type metrics -----------------------------------------------------------
# Consolas advances 0.55em per glyph; generic monospace advances 0.60em.
# size-adjust: 109% lands Consolas at 0.55 * 1.09 = 0.5995em so column math
# holds across Windows, macOS, and Linux.
ADVANCE = 0.5995

ART_COL_WIDTH = 414.0
ART_CELL_ASPECT = 0.54


def art_metrics(cols: int) -> tuple[float, float]:
    """Return (font_size, line_height) that fit `cols` into ART_COL_WIDTH."""
    font = ART_COL_WIDTH / (cols * ADVANCE)
    return font, font * ADVANCE / ART_CELL_ASPECT


PANEL_FONT = 16.0
PANEL_LINE = 20.0
PANEL_COLS = 58
STATS_LEFT_COLS = 29
STATS_RIGHT_COLS = PANEL_COLS - STATS_LEFT_COLS - 3  # 3 for " | "

MARGIN = 15
GUTTER = 18

THEMES = {
    "dark": {
        "art_src": ASCII_SRC_DARK,
        "bg": "#161b22",
        "border": "#30363d",
        "fg": "#c9d1d9",
        "art": "#c9d1d9",
        "key": "#F76E0A",
        "value": "#a5d6ff",
        "dots": "#616e7f",
    },
    "light": {
        "art_src": ASCII_SRC_LIGHT,
        "bg": "#f6f8fa",
        "border": "#d0d7de",
        "fg": "#24292f",
        "art": "#24292f",
        "key": "#bc4c00",
        "value": "#0550ae",
        "dots": "#8c959f",
    },
}

TITLE = "ayzzz@syenzzz"

# Edit any field below to customize your profile card.
INFO: list[tuple[str, str | None] | None] = [
    ("OS", "Windows 11, macOS"),
    ("Uptime", None),  # auto-computed from BIRTHDATE or GitHub created_date
    ("Kernel", "Desktop & AI Tooling Builder"),
    ("IDE", "VS Code, Cursor, Antigravity"),
    ("Motto", "Still waters run deep."),
    None,
    ("Languages", "C#, Python, TypeScript, Swift"),
    ("Stack.Desktop", "WPF, .NET 10, SwiftUI"),
    ("Stack.Web", "React, Node.js, HTML, CSS"),
    ("Focus.AI", "Agents, Skills, MCP, Workflows"),
    None,
    ("Projects", "LaunchPad, CreditShow, aeromech-thesis"),
]

CONTACT: list[tuple[str, str]] = [
    ("Email", "azsyzzz@163.com"),
    ("GitHub", "github.com/Syenzzz"),
]


def esc(text: str) -> str:
    return html.escape(text, quote=False)


# --- Row builder ------------------------------------------------------------
class Row:
    """A fixed-width panel row assembled from fixed segments and elastic fills."""

    def __init__(self) -> None:
        self._segs: list[dict] = []

    def text(self, value: str, cls: str | None = None, eid: str | None = None) -> "Row":
        self._segs.append({"kind": "text", "v": str(value), "cls": cls, "id": eid})
        return self

    def key(self, value: str) -> "Row":
        """Colour dot-separated keys on both sides while keeping dots neutral."""
        parts = str(value).split(".")
        for i, part in enumerate(parts):
            if i:
                self.text(".")
            self.text(part, cls="key")
        return self

    def value(self, v: str, eid: str | None = None) -> "Row":
        return self.text(v, cls="value", eid=eid)

    def fill(self, char: str = ".", cls: str | None = "cc", eid: str | None = None) -> "Row":
        self._segs.append({"kind": "fill", "char": char, "cls": cls, "id": eid})
        return self

    def _fixed_len(self) -> int:
        return sum(len(s["v"]) for s in self._segs if s["kind"] == "text")

    def _fill_widths(self, width: int) -> dict[int, int]:
        fills = [i for i, s in enumerate(self._segs) if s["kind"] == "fill"]
        if not fills:
            return {}
        slack = width - self._fixed_len()
        if slack < len(fills):
            raise SystemExit(
                f"row does not fit in {width} cols (needs {self._fixed_len() + len(fills)}): "
                f"{''.join(s.get('v', '~') for s in self._segs)!r}"
            )
        base, extra = divmod(slack, len(fills))
        return {idx: base + (1 if n < extra else 0) for n, idx in enumerate(fills)}

    def render_inner(self, width: int) -> str:
        widths = self._fill_widths(width)
        out, total = [], 0
        for i, s in enumerate(self._segs):
            body = s["v"] if s["kind"] == "text" else s["char"] * widths[i]
            total += len(body)
            attrs = ""
            if s["cls"]:
                attrs += f' class="{s["cls"]}"'
            if s["id"]:
                attrs += f' id="{s["id"]}"'
            out.append(f"<tspan{attrs}>{esc(body)}</tspan>" if attrs else esc(body))
        assert total == width, f"row rendered {total} cols, expected {width}"
        return "".join(out)

    def render(self, x: int, y: float, width: int) -> str:
        return f'<tspan x="{x}" y="{y:g}">{self.render_inner(width)}</tspan>'


def info_row(key: str, value: str, eid: str | None = None, prefix: bool = True) -> Row:
    r = Row()
    if prefix:
        r.text(". ", cls="cc")
    return (
        r.key(key).text(":")
        .text(" ", cls="cc").fill().text(" ", cls="cc")
        .value(value, eid)
    )


def rule_row(label: str, bold: bool = False) -> Row:
    r = Row()
    r.text(label, cls="title" if bold else None)
    r.text(" -").fill("—", cls=None).text("-")
    return r


def split_stats_row(
    left: tuple[str, str, str],
    right: tuple[str, str, str],
    x: int,
    y: float,
) -> str:
    """Two-column stats row with vertically aligned ` | ` separator."""
    l_inner = info_row(left[0], left[1], eid=left[2], prefix=True).render_inner(STATS_LEFT_COLS)
    r_inner = info_row(right[0], right[1], eid=right[2], prefix=False).render_inner(STATS_RIGHT_COLS)
    return f'<tspan x="{x}" y="{y:g}">{l_inner}<tspan class="cc"> | </tspan>{r_inner}</tspan>'


# --- Data -------------------------------------------------------------------
def last_cycle_start(today: dt.date) -> dt.date:
    anchor = dt.date(today.year, CYCLE_MONTH, CYCLE_DAY)
    if today < anchor:
        anchor = dt.date(today.year - 1, CYCLE_MONTH, CYCLE_DAY)
    return anchor


def format_uptime(today: dt.date) -> str:
    start = last_cycle_start(today)
    months = (today.year - start.year) * 12 + (today.month - start.month)
    days = today.day - start.day
    if days < 0:
        months -= 1
        prev = today.replace(day=1) - dt.timedelta(days=1)
        days += prev.day

    def plural(n: int, word: str) -> str:
        return f"{n} {word}" + ("" if n == 1 else "s")

    return f"{plural(months, 'month')}, {plural(days, 'day')}"


def load_stats() -> dict:
    fallback = {
        "contributions": "--",
        "this_year": "--",
        "followers": "--",
        "since": "Dec 2025",
        "as_of": dt.date.today().isoformat(),
    }
    if not STATS_SRC.exists():
        return fallback
    raw = json.loads(STATS_SRC.read_text(encoding="utf-8"))
    out = dict(fallback)
    for key in ("contributions", "this_year", "followers"):
        if isinstance(raw.get(key), int):
            out[key] = f"{raw[key]:,}"
    for key in ("since", "as_of"):
        if isinstance(raw.get(key), str) and raw[key]:
            out[key] = raw[key]
    return out


def load_art(src: Path) -> list[str]:
    lines = src.read_text(encoding="utf-8").split("\n")
    filled = [i for i, line in enumerate(lines) if line.strip()]
    if not filled:
        raise SystemExit(f"{src} has no content")
    body = [line.rstrip() for line in lines[filled[0]: filled[-1] + 1]]
    indent = min(len(line) - len(line.lstrip()) for line in body if line.strip())
    return [line[indent:] for line in body]


# --- Vertical layout --------------------------------------------------------
LINE_MID = 0.35
LINE_PAD = 0.65


def build_panel(x: int, y0: float) -> tuple[list[str], int]:
    """Render the right info panel with first baseline at y0."""
    st = load_stats()
    today = dt.date.fromisoformat(st["as_of"])
    uptime_str = format_uptime(today)

    items: list[Row | tuple | None] = [rule_row(TITLE, bold=True)]

    for entry in INFO:
        if entry is None:
            items.append(None)
            continue
        key, val = entry
        if key == "Uptime":
            items.append(info_row(key, uptime_str, eid="uptime_data"))
        else:
            items.append(info_row(key, val or ""))

    items.append(None)
    items.append(rule_row("- Contact"))
    items.extend(info_row(k, v) for k, v in CONTACT)

    items.append(None)
    items.append(rule_row("- GitHub Stats"))
    items.append(("split", ("Contributions", st["contributions"], "contrib_total"),
                  ("Followers", st["followers"], "follower_data")))
    items.append(("split", ("This year", st["this_year"], "contrib_year"),
                  ("Since", st["since"], "since_data")))

    out: list[str] = []
    for i, item in enumerate(items):
        y = y0 + i * PANEL_LINE
        if item is None:
            out.append(f'<tspan x="{x}" y="{y:g}" class="cc">.</tspan>')
        elif isinstance(item, tuple) and item[0] == "split":
            out.append(split_stats_row(item[1], item[2], x, y))
        else:
            out.append(item.render(x, y, PANEL_COLS))

    # Blinking terminal prompt cursor
    y = y0 + (len(items) + 1) * PANEL_LINE
    out.append(
        f'<tspan x="{x}" y="{y:g}">'
        f'<tspan class="key">&gt; </tspan>'
        f'<tspan class="value">█'
        f'<animate attributeName="opacity" values="1;0" dur="1.06s"'
        f' calcMode="discrete" repeatCount="indefinite"/>'
        f'</tspan></tspan>'
    )
    return out, len(items) + 2


def build(theme: str) -> str:
    c = THEMES[theme]
    art = load_art(c["art_src"])
    art_cols = max(len(line) for line in art)
    art_font, art_line = art_metrics(art_cols)

    panel_x = int(MARGIN + ART_COL_WIDTH + GUTTER)
    _, panel_rows = build_panel(panel_x, 0.0)

    panel_span = (panel_rows - 1) * PANEL_LINE
    art_span = (len(art) - 1) * art_line
    half = max(panel_span / 2 + LINE_PAD * PANEL_FONT, art_span / 2 + LINE_PAD * art_font)
    axis = MARGIN + half

    panel_lines, _ = build_panel(panel_x, axis - panel_span / 2 + LINE_MID * PANEL_FONT)
    art_y0 = axis - art_span / 2 + LINE_MID * art_font

    width = int(panel_x + PANEL_COLS * PANEL_FONT * ADVANCE + MARGIN)
    height = round(2 * axis)

    art_tspans = "\n".join(
        f'<tspan x="{MARGIN}" y="{art_y0 + i * art_line:.2f}">{esc(line)}</tspan>'
        for i, line in enumerate(art)
    )

    return f"""<?xml version='1.0' encoding='UTF-8'?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}px" height="{height}px"
     viewBox="0 0 {width} {height}"
     font-family="ConsolasFallback,Consolas,Menlo,monospace">
<style>
@font-face {{
  src: local('Consolas'), local('Consolas Bold');
  font-family: 'ConsolasFallback';
  font-display: swap;
  size-adjust: 109%;
}}
.key {{fill: {c['key']};}}
.value {{fill: {c['value']};}}
.title {{fill: {c['key']}; font-weight: bold;}}
.cc {{fill: {c['dots']};}}
text, tspan {{white-space: pre;}}
</style>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" fill="{c['bg']}" stroke="{c['border']}" rx="15"/>
<text fill="{c['art']}" font-size="{art_font:.2f}px" class="ascii">
{art_tspans}
</text>
<text fill="{c['fg']}" font-size="{PANEL_FONT:g}px">
{chr(10).join(panel_lines)}
</text>
</svg>
"""


def main() -> None:
    st = load_stats()
    today = dt.date.fromisoformat(st["as_of"])
    for name, c in THEMES.items():
        art = load_art(c["art_src"])
        cols = max(len(line) for line in art)
        f, ln = art_metrics(cols)
        print(f"{name:>5} art: {cols} cols x {len(art)} lines -> {f:.2f}px / {ln:.2f}px line")
    print(f"uptime   : {format_uptime(today)}")
    print(f"stats    : {'cache/stats.json' if STATS_SRC.exists() else 'fallback placeholders'}")
    for name in THEMES:
        out = ROOT / f"{name}_mode.svg"
        out.write_text(build(name), encoding="utf-8")
        print(f"wrote {out.name} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
