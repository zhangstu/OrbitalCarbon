#!/usr/bin/env python3
"""Build KDE plots for Falcon-9 stage production carbon emissions.

The rocket-production model decomposes stage production carbon as

    C_prod = CI * E / 1e6 + alpha

where CI is in gCO2e/kWh, E is manufacturing electricity in kWh, alpha is
non-electricity production carbon in tCO2e, and C_prod is in tCO2e.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


YEARS = (2024, 2025)
DEFAULT_STAGE_TOTALS = {
    "Falcon-9 stage 1": 423.0,
    "Falcon-9 stage 2": 108.5,
}
DEFAULT_ELECTRICITY_SHARE = 0.29

FIGURE_WIDTH = 900.0
FIGURE_HEIGHT = 430.0
PLOT_LEFT = 142.0
PLOT_RIGHT = 34.0
PLOT_TOP = 54.0
PLOT_BOTTOM = 106.0
TICK_FONT_SIZE = 22.0
LABEL_FONT_SIZE = 28.0
PANEL_TITLE_FONT_SIZE = 26.0
COLORS = {
    "Falcon-9 stage 1": "#008C8C",
    "Falcon-9 stage 2": "#B23A8E",
}
X_AXIS_LABEL = "Carbon (ton)"


@dataclass
class HourlyCI:
    timestamp: str
    value: float


@dataclass
class StageDistribution:
    label: str
    color: str
    total_carbon: float
    electricity_share: float
    average_ci: float
    electricity_carbon: float
    alpha: float
    electricity_kwh: float
    samples: List[float]
    grid: List[float]
    density: List[float]
    bandwidth: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create Falcon-9 stage production-carbon KDE plots."
    )
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--stage1-total", type=float, default=DEFAULT_STAGE_TOTALS["Falcon-9 stage 1"])
    parser.add_argument("--stage2-total", type=float, default=DEFAULT_STAGE_TOTALS["Falcon-9 stage 2"])
    parser.add_argument("--electricity-share", type=float, default=DEFAULT_ELECTRICITY_SHARE)
    parser.add_argument(
        "--average-ci",
        type=float,
        default=None,
        help="Average US grid CI used to infer E. Defaults to the hourly sample mean.",
    )
    parser.add_argument("--grid-points", type=int, default=650)
    parser.add_argument("--hist-bins", type=int, default=40)
    parser.add_argument("--bandwidth-scale", type=float, default=1.0)
    parser.add_argument("--out-svg", default="Figures/rocket_manufacturing_cprod_kde_2024_2025.svg")
    parser.add_argument("--out-pdf", default="Figures/rocket_manufacturing_cprod_kde_2024_2025.pdf")
    parser.add_argument("--out-png", default="Figures/rocket_manufacturing_cprod_kde_2024_2025.png")
    parser.add_argument("--out-density-csv", default="data/rocket_manufacturing_cprod_kde_2024_2025.csv")
    parser.add_argument("--out-samples-csv", default="data/rocket_manufacturing_cprod_samples_2024_2025.csv")
    parser.add_argument("--out-summary-csv", default="data/rocket_manufacturing_cprod_summary_2024_2025.csv")
    return parser.parse_args()


def find_lifecycle_ci_column(fieldnames: Sequence[str]) -> str:
    for fieldname in fieldnames:
        lowered = fieldname.lower()
        if "carbon intensity" in lowered and "life cycle" in lowered:
            return fieldname
    for fieldname in fieldnames:
        lowered = fieldname.lower()
        if "carbon intensity" in lowered and "direct" in lowered:
            return fieldname
    raise KeyError("lifecycle carbon-intensity column")


def find_column(fieldnames: Sequence[str], preferred: Sequence[str]) -> str:
    lower_to_original = {name.lower(): name for name in fieldnames}
    for name in preferred:
        if name.lower() in lower_to_original:
            return lower_to_original[name.lower()]
    raise KeyError(", ".join(preferred))


def read_us_hourly_ci(data_dir: Path) -> List[HourlyCI]:
    samples: List[HourlyCI] = []
    for year in YEARS:
        path = data_dir / f"snapshots_2026-02-10_US-{year}-hourly.csv"
        if not path.exists():
            raise SystemExit(f"Missing hourly US CI snapshot: {path}")
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise SystemExit(f"CSV has no header: {path}")
            try:
                time_column = find_column(reader.fieldnames, ("Datetime (UTC)", "datetime", "timestamp"))
                ci_column = find_lifecycle_ci_column(reader.fieldnames)
            except KeyError as exc:
                raise SystemExit(f"Input CSV is missing required column: {exc}") from exc
            for row in reader:
                try:
                    value = float(row.get(ci_column, ""))
                except ValueError:
                    continue
                if math.isfinite(value):
                    samples.append(HourlyCI(row.get(time_column, ""), value))
    if not samples:
        raise SystemExit("No US hourly CI values were read.")
    return samples


def silverman_bandwidth(values: Sequence[float], scale: float) -> float:
    if len(values) < 2:
        raise ValueError("KDE requires at least two values.")
    std = statistics.pstdev(values)
    if std <= 0:
        std = max(abs(values[0]) * 0.01, 1.0)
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


def make_grid(values: Sequence[float], points: int) -> List[float]:
    lower = min(values)
    upper = max(values)
    span = upper - lower
    if span <= 0:
        span = max(abs(lower) * 0.1, 1.0)
    lower = max(0.0, lower - 0.08 * span)
    upper = upper + 0.08 * span
    step = (upper - lower) / (points - 1)
    return [lower + i * step for i in range(points)]


def histogram_density(values: Sequence[float], x_min: float, x_max: float, bins: int) -> List[Tuple[float, float, float]]:
    width = (x_max - x_min) / bins
    counts = [0] * bins
    for value in values:
        index = int((value - x_min) / width)
        if index < 0:
            continue
        if index >= bins:
            index = bins - 1
        counts[index] += 1
    return [
        (x_min + i * width, x_min + (i + 1) * width, count / (len(values) * width))
        for i, count in enumerate(counts)
    ]


def panel_y_max(density: Sequence[float], histogram: Sequence[Tuple[float, float, float]]) -> float:
    hist_max = max((height for _, _, height in histogram), default=0.0)
    return max(max(density), hist_max) * 1.14


def make_stage_distribution(
    label: str,
    total_carbon: float,
    hourly_ci: Sequence[HourlyCI],
    average_ci: float,
    electricity_share: float,
    grid_points: int,
    bandwidth_scale: float,
) -> StageDistribution:
    electricity_carbon = total_carbon * electricity_share
    alpha = total_carbon * (1.0 - electricity_share)
    electricity_kwh = electricity_carbon * 1_000_000.0 / average_ci
    samples = [ci.value * electricity_kwh / 1_000_000.0 + alpha for ci in hourly_ci]
    grid = make_grid(samples, grid_points)
    bandwidth = silverman_bandwidth(samples, bandwidth_scale)
    density = gaussian_kde(samples, grid, bandwidth)
    return StageDistribution(
        label=label,
        color=COLORS[label],
        total_carbon=total_carbon,
        electricity_share=electricity_share,
        average_ci=average_ci,
        electricity_carbon=electricity_carbon,
        alpha=alpha,
        electricity_kwh=electricity_kwh,
        samples=samples,
        grid=grid,
        density=density,
        bandwidth=bandwidth,
    )


def figure_height(panel_count: int) -> float:
    return FIGURE_HEIGHT


def plot_height() -> float:
    return FIGURE_HEIGHT - PLOT_TOP - PLOT_BOTTOM


def shared_x_limits(stages: Sequence[StageDistribution]) -> Tuple[float, float]:
    return min(min(stage.grid) for stage in stages), max(max(stage.grid) for stage in stages)


def shared_x_ticks(stages: Sequence[StageDistribution]) -> List[float]:
    x_min, x_max = shared_x_limits(stages)
    return nice_ticks(x_min, x_max, target_count=5)


def global_y_max(stages: Sequence[StageDistribution], hist_bins: int) -> float:
    maxima = []
    for stage in stages:
        histogram = histogram_density(stage.samples, min(stage.grid), max(stage.grid), hist_bins)
        maxima.append(panel_y_max(stage.density, histogram))
    return max(maxima)


def legend_label(stage_label: str) -> str:
    return stage_label.replace("Falcon-9 ", "").capitalize()


def nice_ticks(x_min: float, x_max: float, target_count: int = 6) -> List[float]:
    span = x_max - x_min
    if span <= 0:
        return [x_min]
    raw_step = span / max(target_count - 1, 1)
    magnitude = 10 ** math.floor(math.log10(raw_step))
    best_step = magnitude
    for multiplier in (1, 2, 2.5, 5, 10):
        step = multiplier * magnitude
        if raw_step <= step:
            best_step = step
            break
    first = math.ceil(x_min / best_step) * best_step
    ticks = []
    value = first
    while value <= x_max + best_step * 0.5:
        if x_min <= value <= x_max:
            ticks.append(value)
        value += best_step
    return ticks


def format_tick(value: float) -> str:
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    if abs(value) >= 100:
        return f"{value:.1f}"
    return f"{value:.2f}".rstrip("0").rstrip(".")


def format_density_tick(value: float) -> str:
    if value >= 0.1:
        return f"{value:.2f}"
    if value >= 0.01:
        return f"{value:.3f}"
    return f"{value:.4f}"


def svg_path(points: Sequence[Tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    commands = [f"M {head[0]:.2f} {head[1]:.2f}"]
    commands.extend(f"L {x:.2f} {y:.2f}" for x, y in tail)
    return " ".join(commands)


def svg_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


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


def write_svg(path: Path, stages: Sequence[StageDistribution], hist_bins: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w = FIGURE_WIDTH - PLOT_LEFT - PLOT_RIGHT
    plot_h = plot_height()
    fig_h = figure_height(len(stages))
    x_min, x_max = shared_x_limits(stages)
    y_max = global_y_max(stages, hist_bins)

    def xmap(value: float) -> float:
        return PLOT_LEFT + (value - x_min) / (x_max - x_min) * plot_w

    def ymap(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{FIGURE_WIDTH}" height="{fig_h}" viewBox="0 0 {FIGURE_WIDTH} {fig_h}">',
        "<style>",
        "text { font-family: Helvetica, Arial, sans-serif; fill: #202020; }",
        f".panel {{ font-size: {PANEL_TITLE_FONT_SIZE}px; font-weight: 700; }}",
        f".tick {{ font-size: {TICK_FONT_SIZE}px; }}",
        f".label {{ font-size: {LABEL_FONT_SIZE}px; }}",
        "</style>",
        f'<rect x="0" y="0" width="{FIGURE_WIDTH}" height="{fig_h}" fill="#FFFFFF"/>',
    ]

    for stage in stages:
        histogram = histogram_density(stage.samples, min(stage.grid), max(stage.grid), hist_bins)
        points = [(xmap(x), ymap(y)) for x, y in zip(stage.grid, stage.density)]
        fill_points = [(xmap(stage.grid[0]), ymap(0.0))] + points + [(xmap(stage.grid[-1]), ymap(0.0))]
        lines.append(f'<path d="{svg_path(fill_points)} Z" fill="{stage.color}" opacity="0.13" stroke="none"/>')
        for left, right, height in histogram:
            x = xmap(left)
            y = ymap(height)
            width = max(0.0, xmap(right) - x - 0.8)
            bar_height = PLOT_TOP + plot_h - y
            lines.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{bar_height:.2f}" '
                f'fill="{stage.color}" opacity="0.23" stroke="none"/>'
            )

    for stage in stages:
        points = [(xmap(x), ymap(y)) for x, y in zip(stage.grid, stage.density)]
        lines.append(f'<path d="{svg_path(points)}" fill="none" stroke="{stage.color}" stroke-width="3.4"/>')

    lines.append(
        f'<rect x="{PLOT_LEFT}" y="{PLOT_TOP:.2f}" width="{plot_w:.2f}" height="{plot_h:.2f}" '
        'fill="none" stroke="#111111" stroke-width="1.1"/>'
    )
    lines.append(
        f'<text class="panel" x="{PLOT_LEFT:.1f}" y="{PLOT_TOP - 18:.1f}">Falcon-9 stages</text>'
    )

    for tick in (0.0, y_max / 2.0, y_max):
        y = ymap(tick)
        lines.append(
            f'<text class="tick" x="{PLOT_LEFT - 10}" y="{y + 7:.1f}" text-anchor="end">'
            f'{format_density_tick(tick)}</text>'
        )
    for tick in shared_x_ticks(stages):
        x = xmap(tick)
        lines.append(f'<line x1="{x:.2f}" x2="{x:.2f}" y1="{PLOT_TOP + plot_h:.2f}" y2="{PLOT_TOP + plot_h + 8:.2f}" stroke="#111111" stroke-width="1.1"/>')
        lines.append(f'<text class="tick" x="{x:.2f}" y="{PLOT_TOP + plot_h + 29:.1f}" text-anchor="middle">{format_tick(tick)}</text>')

    legend_x = PLOT_LEFT + plot_w - 170.0
    legend_y = PLOT_TOP + 34.0
    for index, stage in enumerate(stages):
        y = legend_y + index * 32.0
        lines.append(f'<line x1="{legend_x:.2f}" x2="{legend_x + 36:.2f}" y1="{y:.2f}" y2="{y:.2f}" stroke="{stage.color}" stroke-width="4.0"/>')
        lines.append(f'<text class="tick" x="{legend_x + 46:.2f}" y="{y + 7:.1f}">{svg_escape(legend_label(stage.label))}</text>')

    lines.append(
        f'<text class="label" x="{FIGURE_WIDTH / 2:.1f}" y="{fig_h - 24}" text-anchor="middle">{X_AXIS_LABEL}</text>'
    )
    lines.append(
        f'<text class="label" x="38" y="{fig_h / 2:.1f}" text-anchor="middle" transform="rotate(-90 38 {fig_h / 2:.1f})">Probability density</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def approximate_text_width(text: str, font_size: float) -> float:
    return len(text) * font_size * 0.52


def write_pdf(path: Path, stages: Sequence[StageDistribution], hist_bins: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w = FIGURE_WIDTH - PLOT_LEFT - PLOT_RIGHT
    plot_h = plot_height()
    fig_h = figure_height(len(stages))
    x_min, x_max = shared_x_limits(stages)
    y_max = global_y_max(stages, hist_bins)
    commands: List[str] = [f"1 1 1 rg 0 0 {FIGURE_WIDTH:.2f} {fig_h:.2f} re f"]

    def pdf_y(svg_y: float) -> float:
        return fig_h - svg_y

    def xmap(value: float) -> float:
        return PLOT_LEFT + (value - x_min) / (x_max - x_min) * plot_w

    def ymap_svg(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    def draw_text(text: str, x_svg: float, y_svg: float, size: float, align: str = "left") -> None:
        x = x_svg
        if align == "center":
            x -= approximate_text_width(text, size) / 2.0
        elif align == "right":
            x -= approximate_text_width(text, size)
        commands.append(f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {pdf_y(y_svg):.2f} Td ({pdf_escape(text)}) Tj ET")

    for stage in stages:
        histogram = histogram_density(stage.samples, min(stage.grid), max(stage.grid), hist_bins)
        rf, gf, bf = blend_with_white(stage.color, 0.13)
        rh, gh, bh = blend_with_white(stage.color, 0.23)
        fill_points = (
            [(xmap(stage.grid[0]), pdf_y(ymap_svg(0.0)))]
            + [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(stage.grid, stage.density)]
            + [(xmap(stage.grid[-1]), pdf_y(ymap_svg(0.0)))]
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

    for stage in stages:
        r, g, b = hex_to_rgb(stage.color)
        commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 3.4 w")
        points = [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(stage.grid, stage.density)]
        first, *rest = points
        path_commands = [f"{first[0]:.2f} {first[1]:.2f} m"]
        path_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest)
        path_commands.append("S")
        commands.append(" ".join(path_commands))

    commands.append(
        "0 0 0 RG 1.1 w "
        f"{PLOT_LEFT:.2f} {pdf_y(PLOT_TOP + plot_h):.2f} {plot_w:.2f} {plot_h:.2f} re S"
    )
    draw_text("Falcon-9 stages", PLOT_LEFT, PLOT_TOP - 18, PANEL_TITLE_FONT_SIZE)

    for tick in (0.0, y_max / 2.0, y_max):
        draw_text(format_density_tick(tick), PLOT_LEFT - 10, ymap_svg(tick) + 7, TICK_FONT_SIZE, "right")
    for tick in shared_x_ticks(stages):
        x = xmap(tick)
        commands.append(f"0 0 0 RG 1.1 w {x:.2f} {pdf_y(PLOT_TOP + plot_h + 8):.2f} m {x:.2f} {pdf_y(PLOT_TOP + plot_h):.2f} l S")
        draw_text(format_tick(tick), x, PLOT_TOP + plot_h + 29, TICK_FONT_SIZE, "center")

    legend_x = PLOT_LEFT + plot_w - 170.0
    legend_y = PLOT_TOP + 34.0
    for index, stage in enumerate(stages):
        y = legend_y + index * 32.0
        r, g, b = hex_to_rgb(stage.color)
        commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 4.0 w {legend_x:.2f} {pdf_y(y):.2f} m {legend_x + 36:.2f} {pdf_y(y):.2f} l S")
        draw_text(legend_label(stage.label), legend_x + 46, y + 7, TICK_FONT_SIZE)

    draw_text(X_AXIS_LABEL, FIGURE_WIDTH / 2, fig_h - 24, LABEL_FONT_SIZE, "center")
    y_label = "Probability density"
    label_width = approximate_text_width(y_label, LABEL_FONT_SIZE)
    commands.append(
        f"0 0 0 rg BT /F1 {LABEL_FONT_SIZE:.1f} Tf "
        f"0 1 -1 0 38.00 {fig_h / 2 - label_width / 2:.2f} Tm "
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


def load_font(size: int, bold: bool = False):
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    candidates = []
    if bold:
        candidates.extend(
            [
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/Library/Fonts/Arial Bold.ttf",
                "/System/Library/Fonts/Supplemental/Helvetica Bold.ttf",
            ]
        )
    candidates.extend(
        [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Helvetica.ttf",
        ]
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def write_png(path: Path, stages: Sequence[StageDistribution], hist_bins: int, scale: float = 2.5) -> None:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fig_h = figure_height(len(stages))
    plot_h = plot_height()
    y_max = global_y_max(stages, hist_bins)
    segments = axis_segments(stages)
    width_px = int(round(FIGURE_WIDTH * scale))
    height_px = int(round(fig_h * scale))
    image = Image.new("RGB", (width_px, height_px), "white")
    draw = ImageDraw.Draw(image)
    font_tick = load_font(int(round(TICK_FONT_SIZE * scale)))
    font_label = load_font(int(round(LABEL_FONT_SIZE * scale)))
    font_panel = load_font(int(round(PANEL_TITLE_FONT_SIZE * scale)), bold=True)

    def s(value: float) -> int:
        return int(round(value * scale))

    def text_xy(text: str, x: float, y: float, font, anchor: str = "la") -> None:
        draw.text((s(x), s(y)), text, fill=(32, 32, 32), font=font, anchor=anchor)

    def ymap(value: float) -> float:
        return PLOT_TOP + plot_h - value / y_max * plot_h

    for segment in segments:
        stage = segment.stage
        histogram = histogram_density(stage.samples, min(stage.grid), max(stage.grid), hist_bins)
        points = [(s(xmap_in_segment(x, segment)), s(ymap(y))) for x, y in zip(stage.grid, stage.density)]
        fill_points = (
            [(s(xmap_in_segment(stage.grid[0], segment)), s(ymap(0.0)))]
            + points
            + [(s(xmap_in_segment(stage.grid[-1], segment)), s(ymap(0.0)))]
        )
        draw.polygon(fill_points, fill=blend255(stage.color, 0.13))
        for left, right, height in histogram:
            x0 = s(xmap_in_segment(left, segment))
            x1 = s(xmap_in_segment(right, segment) - 0.8)
            y0 = s(ymap(height))
            y1 = s(PLOT_TOP + plot_h)
            draw.rectangle((x0, y0, x1, y1), fill=blend255(stage.color, 0.23))

    for segment in segments:
        stage = segment.stage
        points = [(s(xmap_in_segment(x, segment)), s(ymap(y))) for x, y in zip(stage.grid, stage.density)]
        draw.line(points, fill=rgb255(stage.color), width=max(1, s(3.4)))

    for segment in segments:
        draw.rectangle(
            (s(segment.left), s(PLOT_TOP), s(segment.left + segment.width), s(PLOT_TOP + plot_h)),
            outline=(17, 17, 17),
            width=max(1, s(1.1)),
        )
    for left_segment, right_segment in zip(segments, segments[1:]):
        gap_mid = (left_segment.left + left_segment.width + right_segment.left) / 2.0
        for y_base in (PLOT_TOP, PLOT_TOP + plot_h):
            draw.line(
                (s(gap_mid - 10), s(y_base + 8), s(gap_mid - 2), s(y_base - 8)),
                fill=(17, 17, 17),
                width=max(1, s(1.5)),
            )
            draw.line(
                (s(gap_mid + 2), s(y_base + 8), s(gap_mid + 10), s(y_base - 8)),
                fill=(17, 17, 17),
                width=max(1, s(1.5)),
            )
    text_xy("Falcon-9 stages", PLOT_LEFT, PLOT_TOP - 46, font_panel, "la")
    for tick in (0.0, y_max / 2.0, y_max):
        text_xy(format_density_tick(tick), PLOT_LEFT - 10, ymap(tick) - 12, font_tick, "ra")
    for segment in segments:
        for tick in nice_ticks(segment.x_min, segment.x_max):
            x = xmap_in_segment(tick, segment)
            draw.line((s(x), s(PLOT_TOP + plot_h), s(x), s(PLOT_TOP + plot_h + 8)), fill=(17, 17, 17), width=max(1, s(1.1)))
            text_xy(format_tick(tick), x, PLOT_TOP + plot_h + 10, font_tick, "ma")

    legend_x = segments[-1].left + segments[-1].width - 170.0
    legend_y = PLOT_TOP + 34.0
    for index, stage in enumerate(stages):
        y = legend_y + index * 32.0
        draw.line((s(legend_x), s(y), s(legend_x + 36), s(y)), fill=rgb255(stage.color), width=max(1, s(4.0)))
        text_xy(legend_label(stage.label), legend_x + 46, y - 12, font_tick, "la")

    text_xy(X_AXIS_LABEL, FIGURE_WIDTH / 2, fig_h - 50, font_label, "ma")
    y_text = Image.new("RGBA", (s(260), s(46)), (255, 255, 255, 0))
    y_draw = ImageDraw.Draw(y_text)
    y_draw.text((0, 0), "Probability density", fill=(32, 32, 32), font=font_label)
    rotated = y_text.rotate(90, expand=True)
    image.paste(rotated, (s(18), s(fig_h / 2) - rotated.size[1] // 2), rotated)
    image.save(str(path))
    if not path.exists() or path.stat().st_size == 0:
        raise SystemExit(f"Failed to write non-empty PNG: {path}")


def write_density_csv(path: Path, stages: Sequence[StageDistribution]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "stage",
                "cprod_tCO2e",
                "kdeDensity",
                "bandwidth",
                "averageCi_gCO2e_per_kWh",
                "manufacturingElectricity_kWh",
                "alpha_tCO2e",
                "electricityCarbon_tCO2e",
                "totalCarbon_tCO2e",
                "electricityShare",
            ]
        )
        for stage in stages:
            for point, density in zip(stage.grid, stage.density):
                writer.writerow(
                    [
                        stage.label,
                        f"{point:.6f}",
                        f"{density:.12g}",
                        f"{stage.bandwidth:.6f}",
                        f"{stage.average_ci:.6f}",
                        f"{stage.electricity_kwh:.6f}",
                        f"{stage.alpha:.6f}",
                        f"{stage.electricity_carbon:.6f}",
                        f"{stage.total_carbon:.6f}",
                        f"{stage.electricity_share:.6f}",
                    ]
                )


def write_samples_csv(path: Path, hourly_ci: Sequence[HourlyCI], stages: Sequence[StageDistribution]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["datetimeUtc", "stage", "carbonIntensity_gCO2e_per_kWh", "cprod_tCO2e"])
        for stage in stages:
            for ci, cprod in zip(hourly_ci, stage.samples):
                writer.writerow([ci.timestamp, stage.label, f"{ci.value:.6f}", f"{cprod:.6f}"])


def percentile(sorted_values: Sequence[float], p: float) -> float:
    if not sorted_values:
        raise ValueError("percentile requires values.")
    position = (len(sorted_values) - 1) * p
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[int(position)]
    fraction = position - lower
    return sorted_values[lower] * (1.0 - fraction) + sorted_values[upper] * fraction


def write_summary_csv(path: Path, hourly_ci: Sequence[HourlyCI], stages: Sequence[StageDistribution]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ci_values = [ci.value for ci in hourly_ci]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "stage",
                "totalCarbon_tCO2e",
                "electricityShare",
                "averageCi_gCO2e_per_kWh",
                "hourlyCiSampleCount",
                "hourlyCiMean_gCO2e_per_kWh",
                "hourlyCiStd_gCO2e_per_kWh",
                "electricityCarbon_tCO2e",
                "alpha_tCO2e",
                "manufacturingElectricity_kWh",
                "cprodMean_tCO2e",
                "cprodStd_tCO2e",
                "cprodMin_tCO2e",
                "cprodP05_tCO2e",
                "cprodMedian_tCO2e",
                "cprodP95_tCO2e",
                "cprodMax_tCO2e",
                "kdeBandwidth_tCO2e",
            ]
        )
        for stage in stages:
            values = sorted(stage.samples)
            writer.writerow(
                [
                    stage.label,
                    f"{stage.total_carbon:.6f}",
                    f"{stage.electricity_share:.6f}",
                    f"{stage.average_ci:.6f}",
                    str(len(hourly_ci)),
                    f"{statistics.mean(ci_values):.6f}",
                    f"{statistics.pstdev(ci_values):.6f}",
                    f"{stage.electricity_carbon:.6f}",
                    f"{stage.alpha:.6f}",
                    f"{stage.electricity_kwh:.6f}",
                    f"{statistics.mean(stage.samples):.6f}",
                    f"{statistics.pstdev(stage.samples):.6f}",
                    f"{values[0]:.6f}",
                    f"{percentile(values, 0.05):.6f}",
                    f"{percentile(values, 0.50):.6f}",
                    f"{percentile(values, 0.95):.6f}",
                    f"{values[-1]:.6f}",
                    f"{stage.bandwidth:.6f}",
                ]
            )


def main() -> int:
    args = parse_args()
    if not 0.0 <= args.electricity_share <= 1.0:
        raise SystemExit("--electricity-share must be between 0 and 1.")
    hourly_ci = read_us_hourly_ci(Path(args.data_dir))
    ci_values = [sample.value for sample in hourly_ci]
    average_ci = args.average_ci if args.average_ci is not None else statistics.mean(ci_values)
    if average_ci <= 0:
        raise SystemExit("--average-ci must be positive.")

    stage_totals = {
        "Falcon-9 stage 1": args.stage1_total,
        "Falcon-9 stage 2": args.stage2_total,
    }
    stages = [
        make_stage_distribution(
            label=label,
            total_carbon=stage_totals[label],
            hourly_ci=hourly_ci,
            average_ci=average_ci,
            electricity_share=args.electricity_share,
            grid_points=args.grid_points,
            bandwidth_scale=args.bandwidth_scale,
        )
        for label in DEFAULT_STAGE_TOTALS
    ]

    write_density_csv(Path(args.out_density_csv), stages)
    write_samples_csv(Path(args.out_samples_csv), hourly_ci, stages)
    write_summary_csv(Path(args.out_summary_csv), hourly_ci, stages)
    write_svg(Path(args.out_svg), stages, args.hist_bins)
    write_pdf(Path(args.out_pdf), stages, args.hist_bins)
    write_png(Path(args.out_png), stages, args.hist_bins)

    print("Wrote:")
    print(f"  {args.out_svg}")
    print(f"  {args.out_pdf}")
    print(f"  {args.out_png}")
    print(f"  {args.out_density_csv}")
    print(f"  {args.out_samples_csv}")
    print(f"  {args.out_summary_csv}")
    print(f"US hourly CI samples: {len(hourly_ci)}; mean={statistics.mean(ci_values):.3f} gCO2e/kWh")
    for stage in stages:
        print(
            f"{stage.label}: E={stage.electricity_kwh:.2f} kWh; "
            f"alpha={stage.alpha:.3f} tCO2e; "
            f"mean={statistics.mean(stage.samples):.3f} tCO2e; "
            f"std={statistics.pstdev(stage.samples):.3f} tCO2e; "
            f"bandwidth={stage.bandwidth:.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
