"""Build the Korean PDF from reviewed HTML and benchmark artifacts."""

import argparse
import csv
from pathlib import Path
from string import Template
from time import perf_counter

import fitz
from PIL import Image, ImageDraw, ImageFont

from progress import log

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/snowcover1535/range-extrema-benchmark"
STYLE = """
body { font-family: sans-serif; font-size: 11.3pt; color: #223242; line-height: 1.48; }
h1 { font-size: 32pt; line-height: 1.26; color: #12304b; margin: 28pt 0 8pt; }
h2 { font-size: 21pt; line-height: 1.31; color: #12304b; margin: 8pt 0 21pt; }
h2.subtitle { font-size: 17pt; color: #277267; margin: 8pt 0 25pt; }
h3 { font-size: 13.6pt; color: #16675b; margin: 15pt 0 5pt; }
p { margin: 0 0 11pt; }
.section { color: #247267; font-weight: bold; font-size: 10pt; margin: 0 0 9pt; }
.caption { font-size: 9.1pt; color: #46596b; margin: 3pt 0 11pt; }
.small { font-size: 9.4pt; margin: 0 0 7pt; }
.callout, .repo { background: #edf5f3; padding: 9pt 11pt; margin: 8pt 0 13pt; }
a { color: #135c83; }
table { width: 100%; border-collapse: collapse; margin: 5pt 0 10pt; font-size: 9.4pt; }
td, th { border: 0.5pt solid #ccdbe4; padding: 5.5pt 6pt; text-align: left; }
th { background: #e6eef4; color: #12304b; font-weight: bold; }
.metrics { margin-top: 21pt; }
.metrics td { color: #16675b; font-size: 19pt; font-weight: bold; }
"""


def capture():
    proof = (ROOT / "results/validation.log").read_text().splitlines()
    experiment = (ROOT / "results/benchmark.log").read_text().splitlines()
    lines = ["$ make test", *(s for s in proof[:4] if s.startswith("PASS")),
             "", "$ make benchmark", *experiment[-3:]]
    image = Image.new("RGB", (1480, 246), "#142538")
    canvas = ImageDraw.Draw(image)
    font = ImageFont.truetype("DejaVuSansMono.ttf", 21)
    for index, line in enumerate(lines):
        color = "#98ddc2" if line.startswith(("$", "PASS")) else "#eef6ff"
        canvas.text((30, 19 + 26 * index), line, fill=color, font=font)
    image.save(ROOT / "report/run-capture.png")


def html_table(headers, rows):
    header = "".join(f"<th>{item}</th>" for item in headers)
    body = "".join("<tr>" + "".join(f"<td>{item}</td>" for item in row) + "</tr>" for row in rows)
    return f"<table><tr>{header}</tr>{body}</table>"


def values(published):
    with (ROOT / "results/summary.csv").open(newline="") as stream:
        rows = {(int(row["n"]), int(row["w"]), row["pattern"], row["method"]): row
                for row in csv.DictReader(stream)}
    methods = ("scan", "deque", "block")

    def row(method, n=1_000_000, w=240, pattern="walk"):
        return rows[n, w, pattern, method]

    def ms(method, **kwargs):
        return int(row(method, **kwargs)["median_ns"]) / 1e6

    windows = (5, 20, 60, 240, 1000)
    patterns = ("walk", "flat", "shock")
    scales = (100_000, 1_000_000, 10_000_000)
    window_times = {method: [ms(method, w=w) for w in windows] for method in methods}
    block_patterns = [ms("block", pattern=pattern) for pattern in patterns]
    time_headers = ("", "직접 탐색 (ms)", "단조 덱 (ms)", "블록 방식 (ms)")
    return {
        "repo_url": REPO,
        "repo_status": "" if published else "공개 저장소 연결 확인 전 초안",
        **{f"{method}_center": f"{ms(method):.2f}" for method in methods},
        "relative_center": f"{ms('deque') / ms('block'):.2f}",
        "short_multiple": f"{ms('deque', w=5) / ms('scan', w=5):.1f}",
        "deque_low": f"{min(window_times['deque']):.2f}",
        "deque_high": f"{max(window_times['deque']):.2f}",
        "block_low": f"{min(window_times['block']):.2f}",
        "block_high": f"{max(window_times['block']):.2f}",
        "pattern_block_low": f"{min(block_patterns):.2f}",
        "pattern_block_high": f"{max(block_patterns):.2f}",
        "pattern_deque_ratio": f"{ms('deque') / ms('deque', pattern='flat'):.2f}",
        **{f"scale_{method}": f"{ms(method, n=scales[-1]) / ms(method, n=scales[0]):.1f}"
           for method in methods},
        "window_table": html_table(("W", *time_headers[1:]), (
            (f"{w:,}", *(f"{ms(method, w=w):.2f}" for method in methods)) for w in windows
        )),
        "pattern_table": html_table(("패턴", "덱 비교 횟수", "덱 값으로 제거", "덱 시간 만료"), (
            (pattern, *(f"{int(row('deque', pattern=pattern)[key]):,}"
                        for key in ("comparisons", "dominated", "expired")))
            for pattern in patterns
        )),
        "scale_table": html_table(("N", *time_headers[1:]), (
            (f"{n:,}", *(f"{ms(method, n=n):.2f}" for method in methods)) for n in scales
        )),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--published", action="store_true")
    args = parser.parse_args()
    source = (ROOT / "report/report.html").read_text()
    pages = Template(source).substitute(values(args.published)).split("<!-- PAGE -->")
    started = perf_counter()
    total = len(pages) + 1
    log(0, total, "rendering benchmark log excerpt", started)
    capture()
    log(1, total, "log excerpt complete", started)
    doc = fitz.open()
    archive = fitz.Archive(str(ROOT))
    for number, html in enumerate(pages, 1):
        stage = perf_counter()
        page = doc.new_page(width=595.28, height=841.89)
        page.draw_line((56, 43), (539, 43), color=(0.12, 0.43, 0.39), width=1.15)
        page.draw_line((56, 797), (539, 797), color=(0.82, 0.87, 0.90), width=0.55)
        remaining, scale = page.insert_htmlbox(
            (56, 57, 539, 776), html, css=STYLE, archive=archive, scale_low=0.92
        )
        if remaining < 0:
            raise ValueError(f"content overflows page {number}")
        page.insert_text((56, 816), "SIT2001  |  RANGE EXTREMA BENCHMARK", fontsize=8,
                         color=(0.30, 0.36, 0.41))
        page.insert_text((513, 816), f"{number:02d} / {len(pages):02d}", fontsize=8,
                         color=(0.30, 0.36, 0.41))
        log(number + 1, total, f"report page {number} at scale {scale:.3f}", stage)
    doc.set_metadata({"title": "고정 길이 이동 구간 극값 계산의 성능 비교",
                      "subject": "직접 탐색, 단조 덱, 블록 방식"})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output, garbage=4, deflate=True)
    log(total, total, f"saved {args.output.name}", started)


if __name__ == "__main__":
    main()
