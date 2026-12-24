"""Draw the README animations from a real run, and the comparison grid from its raw records.

    python -B tools/make_assets.py

Writes plain SVG with CSS animation to assets/, one file per colour theme. The dots,
row counters, case timelines and results all come from the run. With reduced motion
enabled, a viewer sees the finished picture.
"""
from __future__ import annotations

import json
import shutil
import statistics
import subprocess
import sys
import uuid
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import sales_demo  # noqa: E402
from demo import make_data  # noqa: E402
from rowwitness import reduce_tables, write_new_directory  # noqa: E402

THEMES = {
    "light": dict(bg="#ffffff", panel="#f6f8fa", line="#d0d7de", text="#1f2328", muted="#59636e",
                  sale="#0072b2", price="#e69f00", on_price="#1f2328", bad="#c04f00", good="#00795a", part="#8a6100"),
    "dark": dict(bg="#0d1117", panel="#161b22", line="#30363d", text="#f0f6fc", muted="#9198a1",
                 sale="#56b4e9", price="#e69f00", on_price="#0d1117", bad="#ff8a4c", good="#2fc79a", part="#e3b341"),
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Consolas,'Liberation Mono',monospace"
LABELS = {"plain_join": "Join on product", "keep_latest": "Keep latest price",
          "by_sale_time": "Match sale time"}
COLUMNS, SALES_DOTS, PRICE_DOTS = 24, 240, 120


class Timeline:
    """Collects CSS keyframes. Without animation every element shows its final state."""

    def __init__(self, seconds):
        self.seconds, self.rules, self.names = seconds, [], {}

    def shown(self, intervals, off=0.0, fade=0.2):
        """Class name for an element that is visible during these [start, end) seconds."""
        key = tuple(intervals), off, fade
        if key not in self.names:
            name = self.names[key] = f"k{len(self.names)}"
            level = lambda t: 1 if any(a <= t < b for a, b in intervals) else off  # noqa: E731
            stops = [(0, level(0))]
            for t in sorted({t for pair in intervals for t in pair if 0 < t < self.seconds}):
                stops += [(t, level(t - 0.01)), (min(t + fade, self.seconds), level(t))]
            stops.append((self.seconds, level(self.seconds - 0.01)))
            frames = "".join(f"{100 * t / self.seconds:.3f}%{{opacity:{v}}}" for t, v in stops)
            self.rules.append(f"@keyframes {name}{{{frames}}}.{name}{{opacity:{stops[-1][1]};"
                              f"animation:{name} {self.seconds}s linear infinite}}")
        return self.names[key]

    def css(self):
        return "".join(self.rules) + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def text(x, y, value, size=14, fill="text", weight=400, anchor="start", cls="", font=SANS):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{{{fill}}}" class="{cls}">{escape(value)}</text>')


def document(width, height, title, description, css, body, theme):
    svg = "\n".join(body)
    for name, colour in THEMES[theme].items():
        svg = svg.replace("{" + name + "}", colour)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
            f'aria-labelledby="t d"><title id="t">{escape(title)}</title>'
            f'<desc id="d">{escape(description)}</desc><style>{css}</style>\n{svg}\n</svg>\n')


def trace(source, candidate):
    """Every accepted input of one real reduction, as (rows, set of occupied dots)."""
    steps, check = [], sales_demo.make_check(candidate)
    total = {name: len(frame) for name, frame in source.items()}

    def spy(sales, prices):
        label = check(sales, prices)
        rows = len(sales) + len(prices)
        if not steps or (label == steps[0][2] and rows < steps[-1][0]):
            dots = set(sales.index * SALES_DOTS // total["sales"])
            dots |= set(SALES_DOTS + prices.index * PRICE_DOTS // total["prices"])
            steps.append((rows, dots, label))
        return label

    result = reduce_tables(source, sales_demo.LINK, spy, sales_demo.is_valid)
    assert steps[-1][0] == sum(map(len, result.tables.values()))
    return [(rows, dots) for rows, dots, _ in steps], result


def mark(x, y, good):
    path = "M-7 0 L-2 5 L7 -6" if good else "M-6 -6 L6 6 M6 -6 L-6 6"
    colour = "good" if good else "bad"
    return (f'<g transform="translate({x} {y})"><circle r="16" fill="{{{colour}}}" fill-opacity=".14"/>'
            f'<path d="{path}" fill="none" stroke="{{{colour}}}" stroke-width="3" '
            f'stroke-linecap="round" stroke-linejoin="round"/></g>')


def case_card(case, x, y, cls):
    """One case on a time axis: price changes on the line, the sale above it."""
    at = {t: x + 56 + (t - 1) * 88 for t in (1, 2, 3)}
    line = y + 104
    sale, latest = case["sales"]["rows"][0], max(case["prices"]["rows"], key=lambda p: p["valid_from"])
    future = latest["valid_from"] > sale["sold_at"]
    out = [f'<g class="{cls}"><rect x="{x}" y="{y}" width="288" height="152" rx="10" '
           f'fill="{{panel}}" stroke="{{line}}"/>',
           text(x + 16, y + 26, "Case " + case["name"][-1].upper(), 16, weight=700),
           text(x + 272, y + 26, "latest price: " + ("from the future" if future else "correct"), 14,
                "bad" if future else "good", 600, "end"),
           f'<path d="M{x + 24} {line} H{x + 264}" stroke="{{muted}}" stroke-width="1.5"/>']
    for t, px in at.items():
        out.append(text(px, line + 36, f"time {t}", 14, "muted", anchor="middle"))
    for price in case["prices"]["rows"]:
        px = at[price["valid_from"]]
        out += [f'<circle cx="{px}" cy="{line}" r="15" fill="{{price}}"/>',
                text(px, line + 5, str(price["price"]), 14, "on_price", 700, "middle")]
    sx, px = at[sale["sold_at"]], at[latest["valid_from"]]
    out += [f'<path d="M{sx} {line - 34} V{line}" stroke="{{sale}}" stroke-width="2"/>',
            f'<rect x="{sx - 24}" y="{line - 58}" width="48" height="24" rx="6" fill="{{sale}}"/>',
            text(sx, line - 41, "sale", 14, "bg", 700, "middle")]
    side = 1 if px > sx else -1
    colour = "bad" if future else "good"
    out += [f'<path d="M{px} {line - 19} Q{px} {line - 46} {sx + side * 32} {line - 46}" fill="none" '
            f'stroke="{{{colour}}}" stroke-width="2.5" stroke-dasharray="5 4"/>',
            f'<path d="M{sx + side * 27} {line - 46} l{side * 9} -5 v10 z" fill="{{{colour}}}"/></g>']
    return out


def hero(theme, cases, matrix, traces):
    clock = Timeline(20)
    end = clock.seconds
    (trace_a, result_a), (trace_b, result_b) = traces
    times_a = [1.6 + 3 * i / (len(trace_a) - 1) for i in range(len(trace_a))]
    times_b = [9.6 + 3 * i / (len(trace_b) - 1) for i in range(len(trace_b))]
    total = trace_a[0][0]
    body = [f'<rect x=".5" y=".5" width="959" height="449" rx="14" fill="{{bg}}" stroke="{{line}}"/>']

    captions = [(0, f"A join over {total:,} rows duplicates sales."),
                (1.6, "Delete rows for as long as the same failure survives."),
                (4.7, f"Case A: the bug in {trace_a[-1][0]} rows."),
                (6.2, "A plausible repair passes case A …"),
                (8.0, "… and still uses tomorrow’s price on the full data."),
                (9.6, "Reduce that new failure too."),
                (12.7, f"Case B: the failed repair in {trace_b[-1][0]} rows."),
                (14.4, "A time-aware join passes both cases and the full data.")]
    for (start, words), stop in zip(captions, [s for s, _ in captions[1:]] + [end]):
        body.append(text(32, 46, words, 22, weight=700, cls=clock.shown([(start, stop)])))

    body.append(text(32, 92, "Your data stays local", 16, weight=700))
    starts = [(0, times_a, trace_a), (8.0, times_b, trace_b)]
    for dot in range(SALES_DOTS + PRICE_DOTS):
        spans = []
        for (start, times, steps), limit in zip(starts, (8.0, end)):
            gone = next((t for t, (_, dots) in zip(times, steps) if dot not in dots), limit)
            spans.append((start, gone))
        row, column = divmod(dot, COLUMNS)
        colour = "sale" if dot < SALES_DOTS else "price"
        body.append(f'<circle cx="{38 + column * 11}" cy="{114 + row * 11}" r="4" fill="{{{colour}}}" '
                    f'class="{clock.shown(spans, 0.13)}"/>')
    body += [f'<circle cx="38" cy="290" r="5" fill="{{sale}}"/>', text(50, 295, "sales", 14, "muted"),
             f'<circle cx="112" cy="290" r="5" fill="{{price}}"/>', text(124, 295, "price records", 14, "muted")]
    for steps, times, start, limit in ((trace_a, times_a, 0, 8.0), (trace_b, times_b, 8.0, end)):
        begins = [start, *times[1:]]
        for (rows, _), a, b in zip(steps, begins, [*begins[1:], limit]):
            body.append(text(32, 350, f"{rows:,}", 40, weight=700, cls=clock.shown([(a, b)], fade=0.01)))
    body.append(text(32, 376, "rows left", 16, "muted"))

    body += case_card(cases[0], 324, 78, clock.shown([(4.7, end)]))
    body += case_card(cases[1], 324, 244, clock.shown([(12.7, end)]))

    places = {"case_a": (804, "A"), "case_b": (856, "B"), "full": (908, "Full")}
    body.append(text(640, 92, "Repair", 16, weight=700))
    for x, name in places.values():
        body.append(text(x, 92, name, 16, weight=700, anchor="middle"))
    appears = {("plain_join", "full"): 0.6, ("plain_join", "case_a"): 4.9, ("keep_latest", "case_a"): 6.6,
               ("keep_latest", "full"): 8.3, ("plain_join", "case_b"): 12.9, ("keep_latest", "case_b"): 13.3,
               ("by_sale_time", "case_a"): 14.8, ("by_sale_time", "case_b"): 15.3, ("by_sale_time", "full"): 15.8}
    for i, (candidate, results) in enumerate(matrix.items()):
        y = 142 + i * 84
        body += [f'<path d="M640 {y - 38} H930" stroke="{{line}}"/>',
                 text(640, y - 2, LABELS[candidate], 16, weight=600),
                 text(640, y + 18, candidate, 14, "muted", font=MONO)]
        for column, label in results.items():
            body.append(f'<g class="{clock.shown([(appears[candidate, column], end)])}">'
                        + mark(places[column][0], y, label == "pass") + "</g>")
    body.append(text(32, 426, f"Replayed from a real run on invented data. {result_a.stats.trials} and "
                     f"{result_b.stats.trials} deletions tried.", 14, "muted"))
    return document(960, 450, "RowWitness: two bugs, each reduced to three rows",
                    "A failing join over 150,001 rows is reduced to a three-row case. A repair passes that "
                    "case but uses a future price on the full data, which is reduced to a second case. "
                    "A time-aware join passes both cases and the full data.", clock.css(), body, theme)


def terminal(theme, command, lines):
    clock = Timeline(12)
    height = 92 + 26 * len(lines)
    body = [f'<rect x=".5" y=".5" width="559" height="{height - 1}" rx="12" fill="{{panel}}" stroke="{{line}}"/>']
    body += [f'<circle cx="{24 + 20 * i}" cy="24" r="6" fill="{{line}}"/>' for i in range(3)]
    typed = 1.6
    for i, letter in enumerate("$ " + command):
        if letter != " ":
            start = 0 if i < 2 else 0.4 + typed * i / len(command)
            body.append(text(round(24 + i * 9.4, 1), 64, letter, 16, "muted" if i < 2 else "text", 600,
                             cls=clock.shown([(round(start, 1), clock.seconds)]), font=MONO))
    for i, line in enumerate(lines):
        case, candidate, label = line.split()
        cls, y = clock.shown([(round(2.4 + 0.35 * i, 2), clock.seconds)]), 94 + 26 * i
        good = label == "pass"
        body += [text(24, y, case, 16, "muted", cls=cls, font=MONO),
                 text(108, y, candidate, 16, cls=cls, font=MONO),
                 text(252, y, label, 16, "good" if good else "bad", 600,
                      cls=cls, font=MONO)]
    return document(560, height, "Replaying the exported cases",
                    f"Output of {command}: " + "; ".join(" ".join(x.split()) for x in lines),
                    clock.css(), body, theme)


BUGS = {"shipments": "Duplicating join", "sales": "Tomorrow’s price", "bookings": "Lost bookings",
        "trips": "Boundary day", "orders": "Rare status code", "tickets": "Messy keys",
        "usage": "32-bit overflow", "accounts": "Silent cap at 50 rows"}
APPROACHES = {"H-schema": ("Hypothesis", "column types only"), "H-expert": ("Hypothesis", "expert generator"),
              "H-rows": ("Hypothesis", "on your failing rows"), "RowWitness": ("RowWitness", "on your failing rows")}
SOLVED = 16  # of 20 runs, fixed in docs/hypothesis-comparison.md before the run


def comparison(theme):
    """One cell per bug and approach. Icon, colour and count all carry the outcome."""
    records = json.loads((ROOT / "benchmark" / "results.json").read_text(encoding="utf-8"))["records"]
    body = ['<rect x=".5" y=".5" width="959" height="559" rx="14" fill="{bg}" stroke="{line}"/>',
            text(32, 46, "Expert Hypothesis shared all eight bugs. RowWitness’s first version shared five.", 22,
                 weight=700)]
    left = {name: 300 + 164 * i for i, name in enumerate(APPROACHES)}
    for name, (title, detail) in APPROACHES.items():
        body += [text(left[name], 90, title, 16, weight=700), text(left[name], 110, detail, 14, "muted")]
    icons = {"good": "M-6 0 L-2 5 L6 -5", "part": "M-6 0 H6", "bad": "M-5 -5 L5 5 M5 -5 L-5 5"}
    summary = []
    for i, (problem, bug) in enumerate(BUGS.items()):
        y = 148 + 44 * i
        body += [f'<path d="M32 {y - 25} H928" stroke="{{line}}"/>', text(32, y + 5, bug, 16, weight=600)]
        for name, x in left.items():
            runs = [r for r in records if (r["problem"], r["approach"]) == (problem, name)]
            found, shared = (sum(r[key] for r in runs) for key in ("success", "shareable"))
            state = "good" if shared >= SOLVED else "part" if found >= SOLVED else "bad"
            rows = [sum(r["rows"]) for r in runs if r["success"]]
            detail = f", {statistics.median(rows):g} rows" if state != "bad" else ""
            body += [f'<g transform="translate({x + 12} {y})"><circle r="12" fill="{{{state}}}" '
                     f'fill-opacity=".16"/><path d="{icons[state]}" fill="none" stroke="{{{state}}}" '
                     f'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></g>',
                     text(x + 32, y + 5, f"{found if state == 'part' else shared}/{len(runs)}{detail}", 14)]
            summary.append(f"{bug}, {' '.join(APPROACHES[name])}: {found} found, {shared} shareable")
    body.append('<path d="M32 489 H928" stroke="{line}"/>')
    for x, state, words in ((44, "good", "shareable case"), (204, "part", "found, but export refused"),
                            (434, "bad", f"fewer than {SOLVED} of 20 runs")):
        body += [f'<g transform="translate({x} 514)"><circle r="12" fill="{{{state}}}" fill-opacity=".16"/>'
                 f'<path d="{icons[state]}" fill="none" stroke="{{{state}}}" stroke-width="2.5" '
                 'stroke-linecap="round" stroke-linejoin="round"/></g>', text(x + 20, 519, words, 14)]
    body.append(text(32, 545, "Runs that succeeded out of 20, and the median rows in the case. Eight invented "
                     "bugs, 1,000 checks per run.", 14, "muted"))
    return document(960, 560, "RowWitness compared with three uses of Hypothesis", ". ".join(summary), "",
                    body, theme)


def replay(cases, matrix):
    """Write a real export, run its test file on its own and return the printed lines."""
    scratch = ROOT / "out" / f"assets-{uuid.uuid4().hex}"
    try:
        write_new_directory(scratch, sales_demo.export_files(cases, matrix))
        done = subprocess.run([sys.executable, "-I", "-B", "test_regression.py", "--matrix"], cwd=scratch,
                              capture_output=True, text=True, check=True)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return done.stdout.splitlines()


def render():
    source = make_data()._asdict()
    failing = [sales_demo.plain_join, sales_demo.keep_latest]
    traces = [trace(source, candidate) for candidate in failing]
    cases = [sales_demo.build_case(name, result, candidate, source) for name, (_, result), candidate
             in zip(("case_a", "case_b"), traces, failing)]
    matrix = sales_demo.result_matrix(cases, source)
    lines = replay(cases, matrix)
    files = {}
    for theme in THEMES:
        files[f"story-{theme}.svg"] = hero(theme, cases, matrix, traces)
        files[f"comparison-{theme}.svg"] = comparison(theme)
        files[f"replay-{theme}.svg"] = terminal(theme, "python -B test_regression.py --matrix", lines)
    return files


if __name__ == "__main__":
    (ROOT / "assets").mkdir(exist_ok=True)
    for name, svg in render().items():
        (ROOT / "assets" / name).write_text(svg, encoding="utf-8", newline="\n")
        print(f"assets/{name}  {len(svg) / 1024:.0f} KB")
