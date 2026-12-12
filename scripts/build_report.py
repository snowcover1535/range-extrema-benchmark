"""Build the Korean PDF from reviewed HTML and benchmark artifacts."""

import argparse
import csv
from html import escape
from pathlib import Path
from statistics import median
from string import Template
from time import perf_counter

import fitz

from progress import log
from run_experiment import INPUT_SEEDS, SEED_WINDOWS

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/snowcover1535/range-extrema-benchmark"
WIDTH, HEIGHT = 1080, 607.5
INK = (0.19, 0.23, 0.36)
STYLE = """
body { font-family: sans-serif; font-size: 15.4pt; color: #303651; line-height: 1.47; margin: 0; }
h3 { font-size: 19pt; color: #30395e; margin: 0 0 10pt; }
p { margin: 0 0 12pt; }
ol { margin: 0 0 12pt; }
li { margin-bottom: 5pt; }
.cover-kicker { color: #545e7d; text-align: center; font-size: 16pt; margin: 0 0 15pt; }
.cover-subtitle { color: #6f7898; text-align: center; font-size: 25pt; margin: 0; }
.cover-context { color: #545e7d; text-align: center; font-size: 15.5pt; margin: 9pt 0 0; }
.cover-author { font-size: 15pt; font-weight: bold; margin: 0 0 6pt; }
.cover-link, .cover-note { font-size: 12pt; margin: 0 0 4pt; }
.caption, .muted { font-size: 12.4pt; color: #535d79; margin: 8pt 0 11pt; }
.small { font-size: 12.7pt; margin: 0 0 8pt; }
.panel { background: #f0f1f9; border: 1pt solid #b9bfd3; padding: 13pt 15pt; margin: 0 0 14pt; }
.panel p:last-child { margin-bottom: 0; }
.toc p { font-size: 20pt; margin: 7pt 0 17pt; }
.label { color: #626e91; font-weight: bold; }
.big { font-size: 33pt; font-weight: bold; color: #30395e; margin: 12pt 0 2pt; }
.methods { font-size: 14pt; line-height: 1.36; }
.methods p { margin: 0 0 7pt; }
.methods h3 { margin-bottom: 7pt; }
.methods table { margin-bottom: 8pt; }
.methods td, .methods th { padding: 4pt 8pt; }
pre { font-family: monospace; font-size: 13pt; line-height: 1.22;
      padding: 8pt 10pt; margin: 0 0 10pt; border-left: 2pt solid #737ead; }
.compact table { width: 100%; }
.compact td, .compact th { padding: 2pt 6pt; font-size: 12.6pt; line-height: 1.2; }
.compact th { white-space: nowrap; }
.capture { text-align: center; }
.capture p { margin: 4pt 0 5pt; }
a { color: #3a4d82; }
table { border-collapse: collapse; margin: 2pt 0 12pt; font-size: 13.1pt; }
td, th { border: 0.7pt solid #aeb5cc; padding: 7pt 8pt; text-align: left; }
td { background: #fafafe; }
th { background: #e1e4f0; color: #30395e; font-weight: bold; }
"""


def html_table(headers, rows):
    header = "".join(f"<th>{item}</th>" for item in headers)
    body = "".join("<tr>" + "".join(f"<td>{item}</td>" for item in row) + "</tr>" for row in rows)
    return f"<table><tr>{header}</tr>{body}</table>"


def seed_table():
    with (ROOT / "results/seeds/summary.csv").open(newline="") as stream:
        times = {(int(r["w"]), int(r["seed"]), r["method"]): int(r["median_ns"])
                 for r in csv.DictReader(stream)}
    rows = []
    for w in SEED_WINDOWS:
        gaps = [times[w, s, "scan"] - times[w, s, "deque"] for s in INPUT_SEEDS]
        rows.append((w, f"{median(gaps) / 1e6:+.2f}", sum(g < 0 for g in gaps),
                     sum(g > 0 for g in gaps)))
    return html_table(("W", "차이 중앙값 (ms)", "직접 우세", "덱 우세"), rows)


def values(published, student_id, student_name):
    with (ROOT / "results/summary.csv").open(newline="") as stream:
        rows = {(int(row["n"]), int(row["w"]), row["pattern"], row["method"]): row
                for row in csv.DictReader(stream)}
    with (ROOT / "results/boundary/summary.csv").open(newline="") as stream:
        boundary_rows = {row["method"]: row for row in csv.DictReader(stream)}
    with (ROOT / "results/crossover/summary.csv").open(newline="") as stream:
        crossover = {(int(r["w"]), r["method"]): r for r in csv.DictReader(stream)}
    methods = ("scan", "deque", "block")

    def row(method, n=1_000_000, w=240, pattern="walk"):
        return rows[n, w, pattern, method]

    def ms(method, **kwargs):
        return int(row(method, **kwargs)["median_ns"]) / 1e6

    windows = (5, 20, 60, 240, 1000)
    # Fit the proportional model at W=20, retaining the original timing precision.
    reference_w = 20
    slope = ms("scan", w=reference_w) / reference_w
    window_rows = []
    errors = []
    for w in windows:
        estimate = slope * w
        observed = ms("scan", w=w)
        error_label = "기준점"
        if w != reference_w:
            relative_error = abs(estimate - observed) / observed
            errors.append(relative_error)
            error_label = f"{relative_error:.1%}"
        window_rows.append((f"{w:,}", f"{observed:.2f}", f"{ms('deque', w=w):.2f}",
                            f"{ms('block', w=w):.2f}", f"{estimate:.2f}", error_label))
    deque_median = median(ms("deque", w=w) for w in windows)
    deque_estimate = round(deque_median)
    patterns = ("walk", "flat", "shock")
    scales = (100_000, 1_000_000, 10_000_000)
    block_windows = [ms("block", w=w) for w in windows]
    block_comparisons = int(row("block")["comparisons"])
    deque_comparisons = int(row("deque")["comparisons"])
    time_headers = ("", "직접 탐색 (ms)", "단조 덱 (ms)", "블록 방식 (ms)")
    cross_rows = []
    for w in sorted({w for w, _ in crossover}):
        times = [f"{int(crossover[w, method]['median_ns']) / 1e6:.2f}" for method in methods]
        scan = crossover[w, "scan"]
        cross_rows.append((w, *times, f"{scan['faster_than_deque']}/{scan['repeats']}"))
    author = f"학번 {escape(student_id)}　이름 {escape(student_name)}" if student_id else ""
    return {
        "repo_url": REPO,
        "repo_status": "" if published else "공개 저장소 연결 확인 전 초안",
        "author_line": author,
        "deque_center": f"{ms('deque'):.2f}",
        "block_center": f"{ms('block'):.2f}",
        "block20": f"{ms('block', w=20):.2f}",
        "scan20": f"{ms('scan', w=20):.2f}",
        "deque20": f"{ms('deque', w=20):.2f}",
        "max_error": f"{max(errors):.1%}",
        "slope": f"{slope:.4f}",
        "deque_median": f"{deque_median:.2f}",
        "deque_estimate": deque_estimate,
        "crossing": f"{deque_estimate / slope:.1f}",
        "block_center_count": f"{block_comparisons:,}",
        "block_comparison_ratio": f"{block_comparisons / deque_comparisons:.2f}",
        "relative_center": f"{ms('deque') / ms('block'):.2f}",
        "pattern_ratio": f"{ms('deque') / ms('deque', pattern='shock'):.2f}",
        "pattern_delta": f"{int(row('deque', pattern='shock')['comparisons']) - deque_comparisons:,}",
        "crossover_table": html_table(("W", "직접 탐색", "단조 덱", "블록 방식", "직접 우세"), cross_rows),
        "seed_table": seed_table(),
        "short_multiple": f"{ms('deque', w=5) / ms('scan', w=5):.1f}",
        "block_low": f"{min(block_windows):.2f}",
        "block_high": f"{max(block_windows):.2f}",
        **{f"scale_{method}": f"{ms(method, n=scales[-1]) / ms(method, n=scales[0]):.1f}"
           for method in methods},
        "window_table": html_table(("W", "직접", "덱", "블록", "예측", "오차"), window_rows),
        "pattern_table": html_table(("패턴", "덱 시간 (ms)", "가격 비교", "값으로 제거", "만료"), (
            (pattern, f"{ms('deque', pattern=pattern):.2f}", *(f"{int(row('deque', pattern=pattern)[key]):,}"
                        for key in ("comparisons", "dominated", "expired")))
            for pattern in patterns
        )),
        "scale_table": html_table(("N", *time_headers[1:]), (
            (f"{n:,}", *(f"{ms(method, n=n):.2f}" for method in methods)) for n in scales
        )),
        "boundary_table": html_table(("방법", "중앙값 (ms)", "가격 비교 (회)", "버퍼 (MB)"), (
            (name, f"{int(data['median_ns']) / 1e6:.2f}", f"{int(data['comparisons']):,}",
             f"{int(data['scratch_bytes']) / 1e6:g}")
            for name, data in zip(("직접 탐색", "단조 덱", "블록 방식"),
                                  (boundary_rows[m] for m in methods))
        )),
    }


def draw_frame(page):
    page.draw_rect(page.rect, color=None, fill=(0.88, 0.89, 0.93))
    grid = page.new_shape()
    for x in range(0, int(WIDTH), 10):
        grid.draw_line((x, 0), (x, HEIGHT))
    for y in range(0, int(HEIGHT), 10):
        grid.draw_line((0, y), (WIDTH, y))
    grid.finish(color=(0.98, 0.98, 1), width=0.65)
    grid.commit()
    page.draw_rect((67, 61, 1027, 567), color=INK, fill=INK, width=0.9)
    page.draw_rect((62, 55, 1022, 563), color=INK, fill=(0.94, 0.95, 0.98), width=1.0)
    page.draw_rect((57, 49, 1017, 557), color=INK, fill=(1, 1, 1), width=1.1)
    page.draw_oval((522, 15, 558, 51), color=INK, fill=(0.73, 0.76, 0.83), width=0.9)
    page.draw_circle((540, 22), 2.7, color=INK, fill=(0.93, 0.94, 0.97), width=0.6)
    page.draw_rect((485, 47, 595, 61), color=None, fill=(0.68, 0.71, 0.79))
    page.draw_rect((485, 52, 595, 58), color=None, fill=(0.24, 0.28, 0.37))


def put_html(page, box, html, archive, number):
    spare, scale = page.insert_htmlbox(box, html, css=STYLE, archive=archive, scale_low=0.90)
    if spare < 0:
        raise ValueError(f"content overflows page {number} in {box}")


def put_heading(page, font, text, x, y, size, *, centered=False):
    page.insert_font(fontname="HeadingKR", fontbuffer=font.buffer)
    if centered:
        x -= font.text_length(text, fontsize=size) / 2
    page.insert_text((x, y), text, fontname="HeadingKR", fontsize=size,
                     color=INK, fill=INK, render_mode=2, border_width=0.027)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--published", action="store_true")
    parser.add_argument("--student-id", default="")
    parser.add_argument("--student-name", default="")
    args = parser.parse_args()
    if bool(args.student_id) != bool(args.student_name):
        parser.error("provide both the student ID and student name")
    source = (ROOT / "report/report.html").read_text()
    pages = Template(source).substitute(values(args.published, args.student_id, args.student_name)).split("<!-- PAGE -->")
    started = perf_counter()
    total = len(pages)
    log(0, total, "rendering report", started)
    doc = fitz.open()
    heading_font = fitz.Font("cjk")
    archive = fitz.Archive(str(ROOT))
    for number, html in enumerate(pages, 1):
        stage = perf_counter()
        page = doc.new_page(width=WIDTH, height=HEIGHT)
        draw_frame(page)
        if number == 1:
            title, footer = html.split("<!-- COVER-FOOTER -->")
            kicker, title = title.split("<h1>")
            headings, subtitle = title.split("</h1>")
            put_html(page, (115, 149, 965, 179), kicker, archive, number)
            for index, heading in enumerate(headings.split("<br>")):
                put_heading(page, heading_font, heading, 540, 234 + 61 * index, 50, centered=True)
            put_html(page, (115, 323, 965, 413), subtitle, archive, number)
            put_html(page, (103, 456, 980, 540), footer, archive, number)
        else:
            title, content = html.split("<!-- BODY -->")
            content, _, figure = content.partition("<!-- FIGURE -->")
            left, _, right = content.partition("<!-- SIDE -->")
            header_x = 92
            if number > 2:
                page.insert_text((93, 110), f"{number - 2:02d}", fontsize=23,
                                 color=(0.46, 0.50, 0.62), fontname="hebo")
                header_x = 139
            heading = title.strip().removeprefix("<h2>").removesuffix("</h2>")
            put_heading(page, heading_font, heading, header_x, 109, 33)
            page.draw_line((92, 135), (985, 135), color=(0.77, 0.79, 0.85), width=0.65)
            left_edge = 570 if right else 985
            body_bottom = 382 if figure else 520
            put_html(page, (92, 154, left_edge, body_bottom), left, archive, number)
            if right:
                put_html(page, (598, 154, 985, body_bottom), right, archive, number)
            if figure:
                put_html(page, (92, body_bottom + 5, 985, 532), figure, archive, number)
            page.insert_text((92, 541), "SIT2001  |  RANGE EXTREMA BENCHMARK", fontsize=9, color=INK)
            page.insert_text((944, 541), f"{number:02d} / {len(pages):02d}", fontsize=9, color=INK)
        log(number, total, f"report page {number} rendered", stage)
    doc.set_metadata({"title": "고정 길이 이동 구간 극값 계산의 성능 비교",
                      "subject": "직접 탐색, 단조 덱, 블록 방식"})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output, garbage=4, deflate=True)
    log(total, total, f"saved {args.output.name}", started)


if __name__ == "__main__":
    main()
