#!/usr/bin/env python3
"""Plot EPS and yield KDEs in the same visual style as Figure 2."""

from __future__ import annotations

import argparse
import csv
import math
import random
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple


PANEL_WIDTH = 290.0
PANEL_HEIGHT = 260.0
PLOT_LEFT = 168.0
PLOT_RIGHT = 36.0
PLOT_TOP = 30.0
PLOT_BOTTOM = 106.0
PANEL_GAP = 82.0
TICK_FONT_SIZE = 27.0
LABEL_FONT_SIZE = 35.0
PANEL_TITLE_FONT_SIZE = 32.0

COLORS = {
    "5nm": "#214A9A",
    "7nm": "#238B6E",
    "10nm": "#D45A2A",
    "14/16nm": "#8E44AD",
    "28nm": "#4D4D4D",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create Figure 2-style KDE plots for EPS and yield."
    )
    parser.add_argument("--out-dir", default="Figures")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument(
        "--figure",
        choices=("all", "eps", "yield", "yield-tall"),
        default="all",
    )
    parser.add_argument("--sample-size", type=int, default=3000)
    parser.add_argument("--grid-points", type=int, default=650)
    parser.add_argument("--eps-bandwidth-scale", type=float, default=0.9)
    parser.add_argument("--yield-bandwidth-scale", type=float, default=0.9)
    parser.add_argument("--seed", type=int, default=2027)
    return parser.parse_args()


def eps_values() -> Dict[str, List[float]]:
    return {
        "5nm": [
            2.75 / 1,
            2.75 / 1.2,
            2.75 / 1.6,
            2.75 / 1,
            3.18 / 1,
            3.18 / 1.2,
            3.18 / 1.6,
            3.18 / 1,
        ],
        "7nm": [
            2.72 / 1,
            2.72 / 1.3,
            2.72 / 1.7,
            2.72 / 2.4,
            2.72 / 2.5,
            2.77 / 1,
            2.77 / 1.3,
            2.77 / 1.7,
            2.77 / 2.4,
            2.77 / 2.5,
        ],
        "10nm": [
            1.475,
            1.4751 / 1.3,
            1.475 / 1.7,
            1.475 / 2.4,
            1.475 / 2.5,
            2.09,
            2.09 / 1.3,
            2.09 / 1.7,
            2.09 / 2.4,
            2.09 / 2.5,
        ],
        "14/16nm": [
            1.2,
            1.2 / 1.7 / 1.3,
            1.2 / 2.8 / 1.3,
            1.2 / 3.2 / 1.3,
            1.2 / 3.3 / 1.3,
            1.83,
            1.83 / 1.7 / 1.3,
            1.83 / 2.8 / 1.3,
            1.83 / 3.2 / 1.3,
            1.83 / 3.3 / 1.3,
        ],
        "28nm": [
            0.9,
            0.9 / 1.75,
            0.9 / 2.57,
            0.9 / 2.41,
            0.9 / 2.75,
            1.56,
            1.56 / 1.75,
            1.56 / 2.58,
            1.56 / 2.41,
            1.56 / 2.75,
        ],
    }


def yield_values() -> Dict[str, List[float]]:
    d_5nm = [
        0.1136,
        0.1111,
        0.1086,
        0.1061,
        0.1036,
        0.101525,
        0.09945,
        0.097375,
        0.0953,
        0.094425,
        0.09355,
        0.092675,
        0.0918,
        0.090225,
        0.08865,
        0.087075,
        0.0855,
        0.0849875,
        0.084475,
        0.0839625,
        0.08345,
    ]
    d_7nm = [
        0.1384,
        0.134575,
        0.13075,
        0.126925,
        0.1231,
        0.12015,
        0.1172,
        0.11425,
        0.1113,
        0.10885,
        0.1064,
        0.10395,
        0.1015,
        0.101325,
        0.10115,
        0.100975,
        0.1008,
        0.10083,
        0.10086,
        0.10089,
        0.10092,
    ]
    d_10nm = [
        0.1551,
        0.145175,
        0.13525,
        0.125325,
        0.1154,
        0.11089,
        0.10638,
        0.10187,
        0.09736,
        0.0971875,
        0.097015,
        0.0968425,
        0.09667,
        0.095975,
        0.09528,
        0.094585,
        0.09389,
        0.094585,
        0.09528,
        0.095975,
        0.09667,
    ]
    d_16nm = [
        0.2052,
        0.19262,
        0.18005,
        0.167475,
        0.1549,
        0.14677,
        0.13864,
        0.13051,
        0.12238,
        0.117885,
        0.11339,
        0.108895,
        0.1044,
        0.101925,
        0.09945,
        0.096975,
        0.0945,
        0.092825,
        0.09115,
        0.089475,
        0.0878,
        0.084525,
        0.08125,
        0.077975,
        0.0747,
        0.07465,
        0.0746,
        0.07455,
        0.0745,
        0.073225,
        0.07195,
        0.070675,
        0.0694,
    ]
    return {
        "5nm": [math.exp(-value) for value in d_5nm],
        "7nm": [math.exp(-value) for value in d_7nm],
        "10nm": [math.exp(-value) for value in d_10nm],
        "14/16nm": [math.exp(-value) for value in d_16nm],
    }


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def pstdev(values: Sequence[float]) -> float:
    mu = mean(values)
    return math.sqrt(sum((value - mu) ** 2 for value in values) / len(values))


def silverman_bandwidth(values: Sequence[float], scale: float) -> float:
    if len(values) < 2:
        raise ValueError("KDE requires at least two values.")
    std = pstdev(values)
    if std <= 0:
        std = max(abs(values[0]) * 0.01, 1.0)
    return max(scale * 1.06 * std * (len(values) ** (-0.2)), 1e-6)


def gaussian_kde(values: Sequence[float], grid: Sequence[float], bandwidth: float) -> List[float]:
    coefficient = 1.0 / (len(values) * bandwidth * math.sqrt(2.0 * math.pi))
    density: List[float] = []
    for point in grid:
        total = 0.0
        for value in values:
            z = (point - value) / bandwidth
            if -40.0 < z < 40.0:
                total += math.exp(-0.5 * z * z)
        density.append(coefficient * total)
    return density


def make_grid(x_min: float, x_max: float, points: int) -> List[float]:
    step = (x_max - x_min) / (points - 1)
    return [x_min + step * index for index in range(points)]


def resample_from_kde(
    values: Sequence[float],
    bandwidth: float,
    size: int,
    lower: float,
    upper: float,
    rng: random.Random,
) -> List[float]:
    samples: List[float] = []
    attempts = 0
    max_attempts = size * 200
    while len(samples) < size and attempts < max_attempts:
        attempts += 1
        draw = rng.choice(values) + rng.gauss(0.0, bandwidth)
        if lower <= draw <= upper:
            samples.append(draw)
    if len(samples) < size:
        samples.extend(min(upper, max(lower, rng.choice(values))) for _ in range(size - len(samples)))
    return samples


def histogram_density(values: Sequence[float], x_min: float, x_max: float, bins: int) -> List[Tuple[float, float, float]]:
    width = (x_max - x_min) / bins
    counts = [0] * bins
    for value in values:
        if value < x_min or value > x_max:
            continue
        idx = int((value - x_min) / width)
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1
    denominator = max(1, len(values)) * width
    return [
        (x_min + index * width, x_min + (index + 1) * width, count / denominator)
        for index, count in enumerate(counts)
    ]


def panel_y_max(density: Sequence[float], histogram: Sequence[Tuple[float, float, float]]) -> float:
    hist_max = max((height for _, _, height in histogram), default=0.0)
    return max(max(density), hist_max) * 1.14


def layout_shape(spec: "PlotSpec", panel_count: int) -> Tuple[int, int]:
    columns = spec.columns or panel_count
    columns = max(1, min(columns, panel_count))
    rows = math.ceil(panel_count / columns)
    return columns, rows


def figure_width(spec: "PlotSpec", panel_count: int) -> float:
    columns, _ = layout_shape(spec, panel_count)
    return PLOT_LEFT + PLOT_RIGHT + columns * spec.panel_width + (columns - 1) * spec.panel_gap


def figure_height(spec: "PlotSpec", panel_count: int) -> float:
    _, rows = layout_shape(spec, panel_count)
    return PLOT_TOP + PLOT_BOTTOM + rows * spec.panel_height + (rows - 1) * spec.row_gap


def build_layout(spec: "PlotSpec", panel_count: int) -> Tuple[float, float, float, float, List[Tuple[float, float]]]:
    plot_w = spec.panel_width
    plot_h = spec.panel_height
    fig_w = figure_width(spec, panel_count)
    fig_h = figure_height(spec, panel_count)
    columns, _ = layout_shape(spec, panel_count)
    panels = []
    for index in range(panel_count):
        row = index // columns
        column = index % columns
        panel_left = PLOT_LEFT + column * (plot_w + spec.panel_gap)
        panel_top = PLOT_TOP + row * (plot_h + spec.row_gap)
        panels.append((panel_left, panel_top))
    return plot_w, plot_h, fig_w, fig_h, panels


def svg_path(points: Sequence[Tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    commands = [f"M {head[0]:.2f} {head[1]:.2f}"]
    commands.extend(f"L {x:.2f} {y:.2f}" for x, y in tail)
    return " ".join(commands)


def svg_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def approximate_text_width(text: str, font_size: float) -> float:
    return len(text) * font_size * 0.52


def label_parts(text: str, font_size: float) -> List[Tuple[str, float, float]]:
    if "^2" not in text:
        return [(text, font_size, 0.0)]
    before, after = text.split("^2", 1)
    return [
        (before, font_size, 0.0),
        ("2", font_size * 0.68, -font_size * 0.38),
        (after, font_size, 0.0),
    ]


def label_width(parts: Sequence[Tuple[str, float, float]]) -> float:
    return sum(len(text) * size * 0.45 for text, size, _ in parts)


def label_part_width(text: str, font_size: float) -> float:
    return len(text) * font_size * 0.45


def hex_to_rgb(color: str) -> Tuple[float, float, float]:
    color = color.lstrip("#")
    return tuple(int(color[index : index + 2], 16) / 255.0 for index in (0, 2, 4))  # type: ignore[return-value]


def format_y_tick(value: float, y_max: float) -> str:
    if y_max >= 100:
        return f"{value:.0f}"
    if y_max >= 10:
        return f"{value:.1f}"
    if y_max >= 1:
        return f"{value:.2f}"
    if y_max >= 0.01:
        return f"{value:.3f}"
    return f"{value:.4f}"


def format_x_tick(value: float, decimals: int) -> str:
    if decimals == 0:
        return f"{value:.0f}"
    return f"{value:.{decimals}f}"


class PlotSpec:
    def __init__(
        self,
        stem: str,
        x_label: str,
        x_ticks: Sequence[float],
        x_tick_decimals: int,
        x_min: float,
        x_max: float,
        hist_bins: int,
        bandwidth_scale: float,
        panel_width: float = PANEL_WIDTH,
        panel_height: float = PANEL_HEIGHT,
        panel_gap: float = PANEL_GAP,
        row_gap: float = PANEL_GAP,
        columns: int | None = None,
        tick_font_size: float = TICK_FONT_SIZE,
        label_font_size: float = LABEL_FONT_SIZE,
        panel_title_font_size: float = PANEL_TITLE_FONT_SIZE,
    ) -> None:
        self.stem = stem
        self.x_label = x_label
        self.x_ticks = x_ticks
        self.x_tick_decimals = x_tick_decimals
        self.x_min = x_min
        self.x_max = x_max
        self.hist_bins = hist_bins
        self.bandwidth_scale = bandwidth_scale
        self.panel_width = panel_width
        self.panel_height = panel_height
        self.panel_gap = panel_gap
        self.row_gap = row_gap
        self.columns = columns
        self.tick_font_size = tick_font_size
        self.label_font_size = label_font_size
        self.panel_title_font_size = panel_title_font_size


def write_svg(
    path: Path,
    spec: PlotSpec,
    grid: Sequence[float],
    densities: Mapping[str, Sequence[float]],
    histogram_samples: Mapping[str, Sequence[float]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_w, fig_h, panels = build_layout(spec, len(densities))

    def xmap(value: float, panel_left: float) -> float:
        return panel_left + (value - spec.x_min) / (spec.x_max - spec.x_min) * plot_w

    def ymap(value: float, panel_top: float, y_max: float) -> float:
        return panel_top + plot_h - value / y_max * plot_h

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{fig_w}" height="{fig_h}" viewBox="0 0 {fig_w} {fig_h}">',
        "<style>",
        "text { font-family: Helvetica, Arial, sans-serif; fill: #202020; }",
        f".panel {{ font-size: {spec.panel_title_font_size}px; font-weight: 700; }}",
        f".tick {{ font-size: {spec.tick_font_size}px; }}",
        f".label {{ font-size: {spec.label_font_size}px; }}",
        "</style>",
        f'<rect x="0" y="0" width="{fig_w}" height="{fig_h}" fill="#FFFFFF"/>',
    ]

    for (label, density), (panel_left, panel_top) in zip(densities.items(), panels):
        color = COLORS[label]
        histogram = histogram_density(histogram_samples[label], spec.x_min, spec.x_max, spec.hist_bins)
        y_max = panel_y_max(density, histogram)
        y_ticks = [0.0, y_max / 2.0, y_max]
        points = [(xmap(x, panel_left), ymap(y, panel_top, y_max)) for x, y in zip(grid, density)]
        fill_points = (
            [(xmap(grid[0], panel_left), ymap(0.0, panel_top, y_max))]
            + points
            + [(xmap(grid[-1], panel_left), ymap(0.0, panel_top, y_max))]
        )
        lines.append(f'<path d="{svg_path(fill_points)} Z" fill="{color}" opacity="0.13" stroke="none"/>')
        for left, right, height in histogram:
            bar_x = xmap(left, panel_left)
            bar_y = ymap(height, panel_top, y_max)
            bar_w = max(0.0, xmap(right, panel_left) - bar_x - 0.8)
            bar_h = panel_top + plot_h - bar_y
            lines.append(
                f'<rect x="{bar_x:.2f}" y="{bar_y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" '
                f'fill="{color}" opacity="0.23" stroke="none"/>'
            )
        lines.append(f'<path d="{svg_path(points)}" fill="none" stroke="{color}" stroke-width="3.4"/>')
        lines.append(
            f'<rect x="{panel_left:.2f}" y="{panel_top:.2f}" width="{plot_w:.2f}" height="{plot_h:.2f}" '
            'fill="none" stroke="#111111" stroke-width="1.1"/>'
        )
        lines.append(
            f'<text class="panel" x="{panel_left + 10:.1f}" y="{panel_top + 30:.1f}">'
            f"{svg_escape(label)}</text>"
        )
        for tick in y_ticks:
            y = ymap(tick, panel_top, y_max)
            lines.append(
                f'<text class="tick" x="{panel_left - 10:.1f}" y="{y + 7:.1f}" text-anchor="end">'
                f"{format_y_tick(tick, y_max)}</text>"
            )
        for tick in spec.x_ticks:
            if spec.x_min <= tick <= spec.x_max:
                x = xmap(tick, panel_left)
                lines.append(
                    f'<line x1="{x:.2f}" x2="{x:.2f}" y1="{panel_top + plot_h:.2f}" '
                    f'y2="{panel_top + plot_h + 8:.2f}" stroke="#111111" stroke-width="1.1"/>'
                )
                lines.append(
                    f'<text class="tick" x="{x:.2f}" y="{panel_top + plot_h + 29:.1f}" text-anchor="middle">'
                    f"{format_x_tick(tick, spec.x_tick_decimals)}</text>"
                )

    x_label_parts = label_parts(spec.x_label, spec.label_font_size)
    x_label_chunks = []
    for text, size, offset in x_label_parts:
        if offset:
            x_label_chunks.append(
                f'<tspan baseline-shift="super" font-size="{size:.1f}px">{svg_escape(text)}</tspan>'
            )
        else:
            x_label_chunks.append(svg_escape(text))
    lines.append(
        f'<text class="label" x="{fig_w / 2:.1f}" y="{fig_h - 24}" text-anchor="middle">'
        f"{''.join(x_label_chunks)}</text>"
    )
    y_label_center = PLOT_TOP + (fig_h - PLOT_TOP - PLOT_BOTTOM) / 2
    lines.append(
        f'<text class="label" x="48" y="{y_label_center:.1f}" text-anchor="middle" dy="0.35em" '
        f'transform="rotate(-90 48 {y_label_center:.1f})">Probability density</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_pdf(
    path: Path,
    spec: PlotSpec,
    grid: Sequence[float],
    densities: Mapping[str, Sequence[float]],
    histogram_samples: Mapping[str, Sequence[float]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_w, fig_h, panels = build_layout(spec, len(densities))
    commands: List[str] = [f"1 1 1 rg 0 0 {fig_w:.2f} {fig_h:.2f} re f"]

    def pdf_y(svg_y: float) -> float:
        return fig_h - svg_y

    def xmap(value: float, panel_left: float) -> float:
        return panel_left + (value - spec.x_min) / (spec.x_max - spec.x_min) * plot_w

    def ymap_svg(value: float, panel_top: float, y_max: float) -> float:
        return panel_top + plot_h - value / y_max * plot_h

    def draw_text(text: str, x_svg: float, y_svg: float, size: float, align: str = "left") -> None:
        x = x_svg
        if align == "center":
            x -= approximate_text_width(text, size) / 2.0
        elif align == "right":
            x -= approximate_text_width(text, size)
        commands.append(f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {pdf_y(y_svg):.2f} Td ({pdf_escape(text)}) Tj ET")

    def draw_label(text: str, center_x_svg: float, y_svg: float, size: float) -> None:
        parts = label_parts(text, size)
        x = center_x_svg - label_width(parts) / 2.0
        y = pdf_y(y_svg)
        chunks = [f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {y:.2f} Td"]
        for part_text, part_size, offset in parts:
            if offset:
                chunks.append(f"/F1 {part_size:.1f} Tf {abs(offset):.2f} Ts ({pdf_escape(part_text)}) Tj 0 Ts /F1 {size:.1f} Tf")
            else:
                chunks.append(f"({pdf_escape(part_text)}) Tj")
        chunks.append("ET")
        commands.append(" ".join(chunks))

    for (label, density), (panel_left, panel_top) in zip(densities.items(), panels):
        r, g, b = hex_to_rgb(COLORS[label])
        histogram = histogram_density(histogram_samples[label], spec.x_min, spec.x_max, spec.hist_bins)
        y_max = panel_y_max(density, histogram)
        y_ticks = [0.0, y_max / 2.0, y_max]
        fill_points = (
            [(xmap(grid[0], panel_left), pdf_y(ymap_svg(0.0, panel_top, y_max)))]
            + [(xmap(x, panel_left), pdf_y(ymap_svg(y, panel_top, y_max))) for x, y in zip(grid, density)]
            + [(xmap(grid[-1], panel_left), pdf_y(ymap_svg(0.0, panel_top, y_max)))]
        )
        first_fill, *rest_fill = fill_points
        fill_commands = [f"{first_fill[0]:.2f} {first_fill[1]:.2f} m"]
        fill_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest_fill)
        fill_commands.append("h f")
        rf = 1.0 - (1.0 - r) * 0.13
        gf = 1.0 - (1.0 - g) * 0.13
        bf = 1.0 - (1.0 - b) * 0.13
        commands.append(f"{rf:.4f} {gf:.4f} {bf:.4f} rg " + " ".join(fill_commands))
        rh = 1.0 - (1.0 - r) * 0.23
        gh = 1.0 - (1.0 - g) * 0.23
        bh = 1.0 - (1.0 - b) * 0.23
        for left, right, height in histogram:
            bar_x = xmap(left, panel_left)
            bar_w = max(0.0, xmap(right, panel_left) - bar_x - 0.8)
            bar_top = ymap_svg(height, panel_top, y_max)
            bar_bottom = ymap_svg(0.0, panel_top, y_max)
            commands.append(
                f"{rh:.4f} {gh:.4f} {bh:.4f} rg "
                f"{bar_x:.2f} {pdf_y(bar_bottom):.2f} {bar_w:.2f} {bar_bottom - bar_top:.2f} re f"
            )
        commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 3.4 w")
        points = [(xmap(x, panel_left), pdf_y(ymap_svg(y, panel_top, y_max))) for x, y in zip(grid, density)]
        first, *rest = points
        path_commands = [f"{first[0]:.2f} {first[1]:.2f} m"]
        path_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest)
        path_commands.append("S")
        commands.append(" ".join(path_commands))
        commands.append(
            "0 0 0 RG 1.1 w "
            f"{panel_left:.2f} {pdf_y(panel_top + plot_h):.2f} {plot_w:.2f} {plot_h:.2f} re S"
        )
        draw_text(label, panel_left + 10, panel_top + 30, spec.panel_title_font_size)
        for tick in y_ticks:
            draw_text(
                format_y_tick(tick, y_max),
                panel_left - 10,
                ymap_svg(tick, panel_top, y_max) + 7,
                spec.tick_font_size,
                "right",
            )
        for tick in spec.x_ticks:
            if spec.x_min <= tick <= spec.x_max:
                x = xmap(tick, panel_left)
                commands.append(
                    f"0 0 0 RG 1.1 w {x:.2f} {pdf_y(panel_top + plot_h + 8):.2f} m "
                    f"{x:.2f} {pdf_y(panel_top + plot_h):.2f} l S"
                )
                draw_text(
                    format_x_tick(tick, spec.x_tick_decimals),
                    x,
                    panel_top + plot_h + 29,
                    spec.tick_font_size,
                    "center",
                )

    draw_label(spec.x_label, fig_w / 2, fig_h - 24, spec.label_font_size)
    y_label = "Probability density"
    y_label_width = approximate_text_width(y_label, spec.label_font_size)
    y_label_center = pdf_y(PLOT_TOP + (fig_h - PLOT_TOP - PLOT_BOTTOM) / 2)
    commands.append(
        f"0 0 0 rg BT /F1 {spec.label_font_size:.1f} Tf "
        f"0 1 -1 0 48.00 {y_label_center - y_label_width / 2:.2f} Tm "
        f"({pdf_escape(y_label)}) Tj ET"
    )

    content = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {fig_w:.2f} {fig_h:.2f}] "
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


def write_png_from_pdf(pdf_path: Path, png_path: Path, width: float, height: float) -> None:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        if shutil.which("sips") is None:
            return
        png_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_pdf_path = png_path.with_suffix(".render.pdf")
        shutil.copyfile(pdf_path, tmp_pdf_path)
        subprocess.run(
            [
                "sips",
                "-s",
                "format",
                "png",
                "-z",
                str(round(height * 2.5)),
                str(round(width * 2.5)),
                str(tmp_pdf_path),
                "--out",
                str(png_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        tmp_pdf_path.unlink(missing_ok=True)
    else:
        png_path.parent.mkdir(parents=True, exist_ok=True)
        pdf = pdfium.PdfDocument(str(pdf_path))
        image = pdf[0].render(scale=2.5).to_pil()
        image.save(str(png_path))
    if not png_path.exists() or png_path.stat().st_size == 0:
        raise SystemExit(f"Failed to write non-empty PNG: {png_path}")


def write_density_csv(
    path: Path,
    grid: Sequence[float],
    densities: Mapping[str, Sequence[float]],
    bandwidths: Mapping[str, float],
    source_values: Mapping[str, Sequence[float]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["series", "x", "kdeDensity", "bandwidth", "sourceSampleSize"])
        for label, density in densities.items():
            for x_value, y_value in zip(grid, density):
                writer.writerow(
                    [
                        label,
                        f"{x_value:.8f}",
                        f"{y_value:.12g}",
                        f"{bandwidths[label]:.8f}",
                        len(source_values[label]),
                    ]
                )


def render_plot(
    spec: PlotSpec,
    values_by_label: Mapping[str, Sequence[float]],
    out_dir: Path,
    data_dir: Path,
    sample_size: int,
    grid_points: int,
    seed: int,
) -> None:
    rng = random.Random(seed)
    grid = make_grid(spec.x_min, spec.x_max, grid_points)
    densities: Dict[str, List[float]] = {}
    histogram_samples: Dict[str, List[float]] = {}
    bandwidths: Dict[str, float] = {}

    for label, values in values_by_label.items():
        bandwidth = silverman_bandwidth(values, spec.bandwidth_scale)
        bandwidths[label] = bandwidth
        densities[label] = gaussian_kde(values, grid, bandwidth)
        histogram_samples[label] = resample_from_kde(
            values,
            bandwidth,
            sample_size,
            spec.x_min,
            spec.x_max,
            rng,
        )

    svg_path_out = out_dir / f"{spec.stem}.svg"
    pdf_path_out = out_dir / f"{spec.stem}.pdf"
    png_path_out = out_dir / f"{spec.stem}.png"
    csv_path_out = data_dir / f"{spec.stem}.csv"
    write_svg(svg_path_out, spec, grid, densities, histogram_samples)
    write_pdf(pdf_path_out, spec, grid, densities, histogram_samples)
    write_png_from_pdf(pdf_path_out, png_path_out, figure_width(spec, len(densities)), figure_height(spec, len(densities)))
    write_density_csv(csv_path_out, grid, densities, bandwidths, values_by_label)

    print(f"Wrote {svg_path_out}")
    print(f"Wrote {pdf_path_out}")
    if png_path_out.exists():
        print(f"Wrote {png_path_out}")
    print(f"Wrote {csv_path_out}")
    for label in values_by_label:
        values = values_by_label[label]
        print(
            f"{label}: n={len(values)}, min={min(values):.4f}, "
            f"max={max(values):.4f}, bandwidth={bandwidths[label]:.5f}"
        )


def main() -> int:
    args = parse_args()
    out_dir = Path(args.out_dir)
    data_dir = Path(args.data_dir)

    eps_spec = PlotSpec(
        stem="eps_kde_figure2_style",
        x_label="EPS (kWh/cm^2)",
        x_ticks=(0.0, 1.0, 2.0, 3.0),
        x_tick_decimals=1,
        x_min=0.0,
        x_max=3.6,
        hist_bins=36,
        bandwidth_scale=args.eps_bandwidth_scale,
    )
    yield_spec = PlotSpec(
        stem="yield_kde_figure2_style",
        x_label="Yield",
        x_ticks=(0.80, 0.90, 0.95),
        x_tick_decimals=2,
        x_min=0.75,
        x_max=0.98,
        hist_bins=34,
        bandwidth_scale=args.yield_bandwidth_scale,
        panel_width=265.0,
        panel_height=215.0,
        panel_gap=76.0,
        row_gap=94.0,
        columns=2,
    )
    yield_tall_spec = PlotSpec(
        stem="yield_kde_1x4_tall_style",
        x_label="Yield",
        x_ticks=(0.80, 0.90),
        x_tick_decimals=2,
        x_min=0.75,
        x_max=0.98,
        hist_bins=34,
        bandwidth_scale=args.yield_bandwidth_scale,
        panel_width=310.0,
        panel_height=310.0,
        panel_gap=130.0,
        columns=4,
        tick_font_size=38.0,
        label_font_size=50.0,
        panel_title_font_size=48.0,
    )

    if args.figure in ("all", "eps"):
        render_plot(
            eps_spec,
            eps_values(),
            out_dir,
            data_dir,
            args.sample_size,
            args.grid_points,
            args.seed,
        )
    if args.figure in ("all", "yield"):
        render_plot(
            yield_spec,
            yield_values(),
            out_dir,
            data_dir,
            args.sample_size,
            args.grid_points,
            args.seed + 100,
        )
    if args.figure in ("all", "yield-tall"):
        render_plot(
            yield_tall_spec,
            yield_values(),
            out_dir,
            data_dir,
            args.sample_size,
            args.grid_points,
            args.seed + 200,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
