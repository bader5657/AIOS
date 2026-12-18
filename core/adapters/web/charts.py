"""Grafik untuk web AIOS (rencana W7, Owner 2026-12-18: "Laporan bergrafik di web"; docs/business/web.md).

Charts are drawn on the server as inline SVG: the page runs no script and has no inline style (the
Content-Security-Policy allows neither), so colours come from classes in /gaya.css. Every chart also
has its numbers in a table under "Lihat angka", for anyone who cannot read the picture.
"""
import html

WIDTH = 760
LABEL_WIDTH = 210
VALUE_WIDTH = 150
ROW_HEIGHT = 26
COLUMN_HEIGHT = 220
TOP = 12
AXIS = 64
BOTTOM = 26
LABEL_CHARS = 30


def _e(value):
    return html.escape(str(value), quote=True)


def _short(text, size=LABEL_CHARS):
    text = str(text)
    return text if len(text) <= size else text[:size - 1] + "…"


def _nice(top):
    """A round number at or above top, for the scale of a column chart."""
    if top <= 0:
        return 1
    step = 1
    while step * 10 <= top:
        step *= 10
    for factor in (1, 2, 2.5, 5, 10):
        if step * factor >= top:
            return step * factor
    return step * 10


def compact(value):
    """Rupiah in a few characters, for an axis: 1,2 M, 3,5 jt, 120 rb."""
    value = float(value)
    for size, word in ((1e9, "M"), (1e6, "jt"), (1e3, "rb")):
        if abs(value) >= size:
            number = f"{value / size:.1f}".rstrip("0").rstrip(".").replace(".", ",")
            return f"{number} {word}"
    return f"{value:.0f}"


def columns(chart):
    """Grouped columns: chart.rows = [(label, [value per series], [text per series])]."""
    groups = len(chart.rows) or 1
    count = len(chart.series) or 1
    plot = WIDTH - AXIS - 8
    slot = plot / groups
    bar = max(min(slot * 0.8 / count, 34), 3)
    scale = _nice(max([value for _, values, _ in chart.rows for value in values] + [0]))
    height = TOP + COLUMN_HEIGHT + BOTTOM
    parts = []
    for step in range(5):
        y = TOP + COLUMN_HEIGHT - COLUMN_HEIGHT * step / 4
        parts.append(f'<line class="garis" x1="{AXIS}" y1="{y:.1f}" x2="{WIDTH - 4}" y2="{y:.1f}"/>'
                     f'<text class="sumbu" x="{AXIS - 6}" y="{y + 4:.1f}" text-anchor="end">'
                     f'{_e(compact(scale * step / 4))}</text>')
    for index, (label, values, texts) in enumerate(chart.rows):
        left = AXIS + slot * index + (slot - bar * count) / 2
        for series, value in enumerate(values):
            size = COLUMN_HEIGHT * max(value, 0) / scale
            x = left + bar * series
            parts.append(f'<rect class="s{series}" x="{x:.1f}" y="{TOP + COLUMN_HEIGHT - size:.1f}" '
                         f'width="{bar - 1:.1f}" height="{size:.1f}"><title>{_e(label)} · '
                         f'{_e(chart.series[series])}: {_e(texts[series])}</title></rect>')
        parts.append(f'<text class="sumbu" x="{AXIS + slot * index + slot / 2:.1f}" y="{height - 8}" '
                     f'text-anchor="middle">{_e(label)}</text>')
    return _svg(chart, height, parts)


def bars(chart):
    """Bars across, stacked: chart.rows = [(label, [value per series], text)]; chart.classes names each
    series' class (or one class per row with chart.row_classes)."""
    rows = chart.rows
    height = TOP + ROW_HEIGHT * len(rows) + 4
    plot = WIDTH - LABEL_WIDTH - VALUE_WIDTH
    scale = max([sum(row[1]) for row in rows] + [0]) or 1
    if chart.scale is not None:
        scale = chart.scale
    parts = []
    if chart.mark is not None:
        x = LABEL_WIDTH + plot * min(chart.mark / scale, 1)
        parts.append(f'<line class="batas" x1="{x:.1f}" y1="{TOP - 6}" x2="{x:.1f}" y2="{height}"/>')
    for index, (label, values, text, *_) in enumerate(rows):
        y = TOP + ROW_HEIGHT * index
        parts.append(f'<text class="nama" x="{LABEL_WIDTH - 8}" y="{y + 15}" text-anchor="end">'
                     f'<title>{_e(label)}</title>{_e(_short(label))}</text>')
        x = LABEL_WIDTH
        for series, value in enumerate(values):
            size = plot * min(max(value, 0) / scale, 1)
            kind = chart.row_classes[index] if chart.row_classes else chart.classes[series]
            if size > 0:
                parts.append(f'<rect class="{kind}" x="{x:.1f}" y="{y + 3}" width="{size:.1f}" '
                             f'height="{ROW_HEIGHT - 8}" rx="3"><title>{_e(label)}: {_e(text)}</title></rect>')
            x += size
        if chart.mark is not None:  # A fixed column, clear of the minimum's line.
            x = LABEL_WIDTH + plot + 4
        parts.append(f'<text class="nilai" x="{x + 6:.1f}" y="{y + 15}">{_e(text)}</text>')
    return _svg(chart, height, parts)


def _svg(chart, height, parts):
    return (f'<svg class="grafik" viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{_e(chart.title)}">'
            + "".join(parts) + "</svg>")


def legend(chart):
    if len(chart.series) < 2:
        return ""
    classes = chart.classes or [f"s{index}" for index in range(len(chart.series))]
    return '<div class="legenda">' + "".join(
        f'<span><svg viewBox="0 0 10 10" class="titik"><rect class="{kind}" width="10" height="10" rx="2"/>'
        f'</svg>{_e(name)}</span>' for kind, name in zip(classes, chart.series)) + "</div>"


def numbers(chart):
    """The chart's numbers as a table, folded under "Lihat angka". A bar row may carry a 4th item: the
    text of each stacked part, shown before the total."""
    rows = []
    for row in chart.rows:
        if chart.kind == "kolom":
            rows.append((row[0], list(row[2])))
        else:
            rows.append((row[0], (list(row[3]) if len(row) > 3 else []) + [row[2]]))
    names = list(chart.series)
    if chart.kind != "kolom" and any(len(row) > 3 for row in chart.rows):
        names.append("Jumlah")
    head = "".join(f'<th class="n">{_e(name)}</th>' for name in names)
    body = "".join(f"<tr><td>{_e(label)}</td>" + "".join(f'<td class="n">{_e(text)}</td>' for text in texts)
                   + "</tr>" for label, texts in rows)
    return (f'<details class="angka"><summary>Lihat angka</summary><table><tr><th>{_e(chart.label)}</th>{head}'
            f"</tr>{body}</table></details>")


def render(chart):
    """One chart in a white box: title, legend, picture, note, numbers."""
    if not chart.rows:
        picture = f'<p class="cat">{_e(chart.empty)}</p>'
    else:
        picture = (legend(chart) + (columns(chart) if chart.kind == "kolom" else bars(chart))
                   + numbers(chart))
    note = f'<p class="cat">{_e(chart.note)}</p>' if chart.note else ""
    return f'<section class="kotak gr"><h2>{_e(chart.title)}</h2>{note}{picture}</section>'
