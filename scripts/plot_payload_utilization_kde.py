#!/usr/bin/env python3
"""Build the Falcon-9 payload-utilization KDE figure."""

from __future__ import annotations

import argparse
import csv
import math
import re
import statistics
from pathlib import Path
from typing import List, Sequence, Tuple


FIGURE_WIDTH = 900.0
FIGURE_HEIGHT = 430.0
PLOT_LEFT = 142.0
PLOT_RIGHT = 34.0
PLOT_TOP = 28.0
PLOT_BOTTOM = 104.0
Y_LABEL_X = 42.0
TICK_FONT_SIZE = 22.0
LABEL_FONT_SIZE = 28.0
LINE_COLOR = "#0B559F"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create payload-utilization KDE figure.")
    parser.add_argument("--input", default="data/falcon9_payload_utilization_leo_percent.csv")
    parser.add_argument("--out-pdf", default="payload_u.pdf")
    parser.add_argument("--out-svg", default="payload_u.svg")
    parser.add_argument("--out-png", default="payload_u.png")
    parser.add_argument("--out-density-csv", default="data/payload_utilization_kde.csv")
    parser.add_argument("--grid-points", type=int, default=650)
    parser.add_argument("--hist-bins", type=int, default=24)
    parser.add_argument("--bandwidth-scale", type=float, default=1.0)
    parser.add_argument(
        "--recent-years",
        type=int,
        default=3,
        help="Use the most recent N launch years available in the input data.",
    )
    return parser.parse_args()


def launch_year(launch_date: str) -> int | None:
    match = re.search(r"(20\d{2})", launch_date)
    if match is None:
        return None
    return int(match.group(1))


def read_values(path: Path, recent_years: int) -> Tuple[List[float], int, int]:
    rows: List[Tuple[int, float]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise SystemExit(f"CSV has no header: {path}")
        for row in reader:
            if row.get("Orbit_Class", "") != "LEO-like":
                continue
            year = launch_year(row.get("Launch_Date", ""))
            if year is None:
                continue
            try:
                value = float(row["Payload_Utilization"])
            except (KeyError, ValueError):
                continue
            if math.isfinite(value) and 0.0 <= value <= 1.0:
                rows.append((year, value))
    if len(rows) < 2:
        raise SystemExit(f"Need at least two LEO-like utilization values from {path}")
    if recent_years <= 0:
        raise SystemExit("--recent-years must be positive.")
    max_year = max(year for year, _ in rows)
    min_year = max_year - recent_years + 1
    values = [value for year, value in rows if year >= min_year]
    if len(values) < 2:
        raise SystemExit(
            f"Need at least two LEO-like utilization values for {min_year}-{max_year} from {path}"
        )
    return values, min_year, max_year


def silverman_bandwidth(values: Sequence[float], scale: float) -> float:
    std = statistics.pstdev(values)
    if std <= 0:
        std = 0.01
    return max(scale * 1.06 * std * (len(values) ** (-0.2)), 1e-6)


def gaussian_kde(values: Sequence[float], grid: Sequence[float], bandwidth: float) -> List[float]:
    coefficient = 1.0 / (len(values) * bandwidth * math.sqrt(2.0 * math.pi))
    densities: List[float] = []
    for point in grid:
        total = 0.0
        for value in values:
            z = (point - value) / bandwidth
            if -40.0 < z < 40.0:
                total += math.exp(-0.5 * z * z)
        densities.append(coefficient * total)
    return densities


def make_grid(points: int) -> List[float]:
    step = 1.0 / (points - 1)
    return [i * step for i in range(points)]


def histogram_density(values: Sequence[float], bins: int) -> List[Tuple[float, float, float]]:
    width = 1.0 / bins
    counts = [0] * bins
    for value in values:
        index = int(value / width)
        if index >= bins:
            index = bins - 1
        counts[index] += 1
    return [
        (i * width, (i + 1) * width, count / (len(values) * width))
        for i, count in enumerate(counts)
    ]


def nice_ticks() -> List[float]:
    return [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]


def format_tick(value: float) -> str:
    return f"{value:.1f}"


def format_density_tick(value: float) -> str:
    if abs(value) < 1e-12:
        return "0"
    if value >= 1.0:
        return f"{value:.0f}" if abs(value - round(value)) < 1e-6 else f"{value:.1f}"
    return f"{value:.3f}".rstrip("0").rstrip(".")


def svg_path(points: Sequence[Tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    commands = [f"M {head[0]:.2f} {head[1]:.2f}"]
    commands.extend(f"L {x:.2f} {y:.2f}" for x, y in tail)
    return " ".join(commands)


def hex_to_rgb(color: str) -> Tuple[float, float, float]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def blend_with_white(color: str, opacity: float) -> Tuple[float, float, float]:
    r, g, b = hex_to_rgb(color)
    return (
        1.0 - (1.0 - r) * opacity,
        1.0 - (1.0 - g) * opacity,
        1.0 - (1.0 - b) * opacity,
    )


def plot_geometry() -> Tuple[float, float, float]:
    return FIGURE_WIDTH - PLOT_LEFT - PLOT_RIGHT, FIGURE_HEIGHT - PLOT_TOP - PLOT_BOTTOM, FIGURE_HEIGHT


def write_density_csv(path: Path, grid: Sequence[float], density: Sequence[float], bandwidth: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["payloadUtilization", "kdeDensity", "bandwidth"])
        for x, y in zip(grid, density):
            writer.writerow([f"{x:.6f}", f"{y:.12g}", f"{bandwidth:.6f}"])


def write_svg(path: Path, values: Sequence[float], grid: Sequence[float], density: Sequence[float], hist_bins: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_h = plot_geometry()
    histogram = histogram_density(values, hist_bins)
    y_max = max(max(density), max(height for _, _, height in histogram)) * 1.14

    def xmap(value: float) -> float:
        return PLOT_LEFT + value * plot_w

    def ymap(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    points = [(xmap(x), ymap(y)) for x, y in zip(grid, density)]
    fill_points = [(xmap(grid[0]), ymap(0.0))] + points + [(xmap(grid[-1]), ymap(0.0))]
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{FIGURE_WIDTH}" height="{fig_h}" viewBox="0 0 {FIGURE_WIDTH} {fig_h}">',
        "<style>",
        "text { font-family: Helvetica, Arial, sans-serif; fill: #202020; }",
        f".tick {{ font-size: {TICK_FONT_SIZE}px; }}",
        f".label {{ font-size: {LABEL_FONT_SIZE}px; }}",
        "</style>",
        f'<rect x="0" y="0" width="{FIGURE_WIDTH}" height="{fig_h}" fill="#FFFFFF"/>',
        f'<path d="{svg_path(fill_points)} Z" fill="{LINE_COLOR}" opacity="0.13" stroke="none"/>',
    ]
    for left, right, height in histogram:
        x = xmap(left)
        y = ymap(height)
        width = max(0.0, xmap(right) - x - 0.8)
        bar_height = PLOT_TOP + plot_h - y
        lines.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{bar_height:.2f}" '
            f'fill="{LINE_COLOR}" opacity="0.23" stroke="none"/>'
        )
    lines.append(f'<path d="{svg_path(points)}" fill="none" stroke="{LINE_COLOR}" stroke-width="3.4"/>')
    lines.append(
        f'<rect x="{PLOT_LEFT}" y="{PLOT_TOP:.2f}" width="{plot_w:.2f}" height="{plot_h:.2f}" '
        'fill="none" stroke="#111111" stroke-width="1.1"/>'
    )
    for tick in (0.0, y_max / 2.0, y_max):
        y = ymap(tick)
        lines.append(f'<text class="tick" x="{PLOT_LEFT - 10}" y="{y + 7:.1f}" text-anchor="end">{format_density_tick(tick)}</text>')
    for tick in nice_ticks():
        x = xmap(tick)
        lines.append(f'<line x1="{x:.2f}" x2="{x:.2f}" y1="{PLOT_TOP + plot_h:.2f}" y2="{PLOT_TOP + plot_h + 8:.2f}" stroke="#111111" stroke-width="1.1"/>')
        lines.append(f'<text class="tick" x="{x:.2f}" y="{PLOT_TOP + plot_h + 29:.1f}" text-anchor="middle">{format_tick(tick)}</text>')
    legend_x = PLOT_LEFT + plot_w - 170.0
    legend_y = PLOT_TOP + 34.0
    lines.append(f'<line x1="{legend_x:.2f}" x2="{legend_x + 36:.2f}" y1="{legend_y:.2f}" y2="{legend_y:.2f}" stroke="{LINE_COLOR}" stroke-width="4.0"/>')
    lines.append(f'<text class="tick" x="{legend_x + 46:.2f}" y="{legend_y + 7:.1f}">Falcon-9</text>')
    lines.append(f'<text class="label" x="{PLOT_LEFT + plot_w / 2.0:.1f}" y="{fig_h - 24}" text-anchor="middle">Payload utilization</text>')
    y_label_center = PLOT_TOP + plot_h / 2.0
    lines.append(
        f'<text class="label" x="{Y_LABEL_X}" y="{y_label_center:.1f}" text-anchor="middle" '
        f'transform="rotate(-90 {Y_LABEL_X} {y_label_center:.1f})">Probability density</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def approximate_text_width(text: str, font_size: float) -> float:
    return len(text) * font_size * 0.52


def write_pdf(path: Path, values: Sequence[float], grid: Sequence[float], density: Sequence[float], hist_bins: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_h = plot_geometry()
    histogram = histogram_density(values, hist_bins)
    y_max = max(max(density), max(height for _, _, height in histogram)) * 1.14
    commands: List[str] = [f"1 1 1 rg 0 0 {FIGURE_WIDTH:.2f} {fig_h:.2f} re f"]

    def pdf_y(svg_y: float) -> float:
        return fig_h - svg_y

    def xmap(value: float) -> float:
        return PLOT_LEFT + value * plot_w

    def ymap_svg(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    def draw_text(text: str, x_svg: float, y_svg: float, size: float, align: str = "left") -> None:
        x = x_svg
        if align == "center":
            x -= approximate_text_width(text, size) / 2.0
        elif align == "right":
            x -= approximate_text_width(text, size)
        commands.append(f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {pdf_y(y_svg):.2f} Td ({pdf_escape(text)}) Tj ET")

    r, g, b = hex_to_rgb(LINE_COLOR)
    rf, gf, bf = blend_with_white(LINE_COLOR, 0.13)
    rh, gh, bh = blend_with_white(LINE_COLOR, 0.23)
    fill_points = (
        [(xmap(grid[0]), pdf_y(ymap_svg(0.0)))]
        + [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(grid, density)]
        + [(xmap(grid[-1]), pdf_y(ymap_svg(0.0)))]
    )
    first_fill, *rest_fill = fill_points
    fill_commands = [f"{first_fill[0]:.2f} {first_fill[1]:.2f} m"]
    fill_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest_fill)
    fill_commands.append("h f")
    commands.append(f"{rf:.4f} {gf:.4f} {bf:.4f} rg " + " ".join(fill_commands))
    for left, right, height in histogram:
        bar_x = xmap(left)
        bar_w = max(0.0, xmap(right) - bar_x - 0.8)
        bar_top = ymap_svg(height)
        bar_bottom = ymap_svg(0.0)
        commands.append(
            f"{rh:.4f} {gh:.4f} {bh:.4f} rg "
            f"{bar_x:.2f} {pdf_y(bar_bottom):.2f} {bar_w:.2f} {bar_bottom - bar_top:.2f} re f"
        )
    commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 3.4 w")
    points = [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(grid, density)]
    first, *rest = points
    path_commands = [f"{first[0]:.2f} {first[1]:.2f} m"]
    path_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest)
    path_commands.append("S")
    commands.append(" ".join(path_commands))
    commands.append(
        "0 0 0 RG 1.1 w "
        f"{PLOT_LEFT:.2f} {pdf_y(PLOT_TOP + plot_h):.2f} {plot_w:.2f} {plot_h:.2f} re S"
    )
    for tick in (0.0, y_max / 2.0, y_max):
        draw_text(format_density_tick(tick), PLOT_LEFT - 10, ymap_svg(tick) + 7, TICK_FONT_SIZE, "right")
    for tick in nice_ticks():
        x = xmap(tick)
        commands.append(f"0 0 0 RG 1.1 w {x:.2f} {pdf_y(PLOT_TOP + plot_h + 8):.2f} m {x:.2f} {pdf_y(PLOT_TOP + plot_h):.2f} l S")
        draw_text(format_tick(tick), x, PLOT_TOP + plot_h + 29, TICK_FONT_SIZE, "center")
    legend_x = PLOT_LEFT + plot_w - 170.0
    legend_y = PLOT_TOP + 34.0
    commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 4.0 w {legend_x:.2f} {pdf_y(legend_y):.2f} m {legend_x + 36:.2f} {pdf_y(legend_y):.2f} l S")
    draw_text("Falcon-9", legend_x + 46, legend_y + 7, TICK_FONT_SIZE)
    draw_text("Payload utilization", PLOT_LEFT + plot_w / 2.0, fig_h - 24, LABEL_FONT_SIZE, "center")
    y_label = "Probability density"
    label_width = approximate_text_width(y_label, LABEL_FONT_SIZE)
    y_label_center_pdf = fig_h - (PLOT_TOP + plot_h / 2.0)
    commands.append(
        f"0 0 0 rg BT /F1 {LABEL_FONT_SIZE:.1f} Tf "
        f"0 1 -1 0 {Y_LABEL_X:.2f} {y_label_center_pdf - label_width / 2:.2f} Tm "
        f"({pdf_escape(y_label)}) Tj ET"
    )
    content = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {FIGURE_WIDTH:.2f} {fig_h:.2f}] "
            ).encode("ascii")
            + b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode("ascii"))
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(bytes(pdf))


def rgb255(color: str) -> Tuple[int, int, int]:
    r, g, b = hex_to_rgb(color)
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def blend255(color: str, opacity: float) -> Tuple[int, int, int]:
    r, g, b = blend_with_white(color, opacity)
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def load_font(size: int):
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for candidate in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Helvetica.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def write_png(path: Path, values: Sequence[float], grid: Sequence[float], density: Sequence[float], hist_bins: int, scale: float = 2.5) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_h = plot_geometry()
    histogram = histogram_density(values, hist_bins)
    y_max = max(max(density), max(height for _, _, height in histogram)) * 1.14
    image = Image.new("RGB", (int(round(FIGURE_WIDTH * scale)), int(round(fig_h * scale))), "white")
    draw = ImageDraw.Draw(image)
    font_tick = load_font(int(round(TICK_FONT_SIZE * scale)))
    font_label = load_font(int(round(LABEL_FONT_SIZE * scale)))

    def s(value: float) -> int:
        return int(round(value * scale))

    def text_xy(text: str, x: float, y: float, font, anchor: str = "la") -> None:
        draw.text((s(x), s(y)), text, fill=(32, 32, 32), font=font, anchor=anchor)

    def xmap(value: float) -> float:
        return PLOT_LEFT + value * plot_w

    def ymap(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    points = [(s(xmap(x)), s(ymap(y))) for x, y in zip(grid, density)]
    fill_points = [(s(xmap(grid[0])), s(ymap(0.0)))] + points + [(s(xmap(grid[-1])), s(ymap(0.0)))]
    draw.polygon(fill_points, fill=blend255(LINE_COLOR, 0.13))
    for left, right, height in histogram:
        x0 = s(xmap(left))
        x1 = s(xmap(right) - 0.8)
        y0 = s(ymap(height))
        y1 = s(PLOT_TOP + plot_h)
        draw.rectangle((x0, y0, x1, y1), fill=blend255(LINE_COLOR, 0.23))
    draw.line(points, fill=rgb255(LINE_COLOR), width=max(1, s(3.4)))
    draw.rectangle((s(PLOT_LEFT), s(PLOT_TOP), s(PLOT_LEFT + plot_w), s(PLOT_TOP + plot_h)), outline=(17, 17, 17), width=max(1, s(1.1)))
    for tick in (0.0, y_max / 2.0, y_max):
        text_xy(format_density_tick(tick), PLOT_LEFT - 10, ymap(tick) - 12, font_tick, "ra")
    for tick in nice_ticks():
        x = xmap(tick)
        draw.line((s(x), s(PLOT_TOP + plot_h), s(x), s(PLOT_TOP + plot_h + 8)), fill=(17, 17, 17), width=max(1, s(1.1)))
        text_xy(format_tick(tick), x, PLOT_TOP + plot_h + 10, font_tick, "ma")
    legend_x = PLOT_LEFT + plot_w - 170.0
    legend_y = PLOT_TOP + 34.0
    draw.line((s(legend_x), s(legend_y), s(legend_x + 36), s(legend_y)), fill=rgb255(LINE_COLOR), width=max(1, s(4.0)))
    text_xy("Falcon-9", legend_x + 46, legend_y - 12, font_tick, "la")
    text_xy("Payload utilization", PLOT_LEFT + plot_w / 2.0, fig_h - 50, font_label, "ma")
    y_text = Image.new("RGBA", (s(260), s(46)), (255, 255, 255, 0))
    y_draw = ImageDraw.Draw(y_text)
    y_draw.text((0, 0), "Probability density", fill=(32, 32, 32), font=font_label)
    rotated = y_text.rotate(90, expand=True)
    image.paste(rotated, (s(4), s(PLOT_TOP + plot_h / 2.0) - rotated.size[1] // 2), rotated)
    image.save(str(path))


def main() -> int:
    args = parse_args()
    values, min_year, max_year = read_values(Path(args.input), args.recent_years)
    grid = make_grid(args.grid_points)
    bandwidth = silverman_bandwidth(values, args.bandwidth_scale)
    density = gaussian_kde(values, grid, bandwidth)
    write_density_csv(Path(args.out_density_csv), grid, density, bandwidth)
    write_svg(Path(args.out_svg), values, grid, density, args.hist_bins)
    write_pdf(Path(args.out_pdf), values, grid, density, args.hist_bins)
    write_png(Path(args.out_png), values, grid, density, args.hist_bins)
    print("Wrote:")
    print(f"  {args.out_pdf}")
    print(f"  {args.out_svg}")
    print(f"  {args.out_png}")
    print(f"  {args.out_density_csv}")
    print(
        f"Payload utilization {min_year}-{max_year}: n={len(values)}, mean={statistics.mean(values):.3f}, "
        f"std={statistics.pstdev(values):.3f}, bandwidth={bandwidth:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
