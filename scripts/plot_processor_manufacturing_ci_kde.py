#!/usr/bin/env python3
"""Build weighted KDE plots for IC manufacturing CI.

The weights follow Table 1 in AnonymousSubmission2027.tex, using 2022 wafer
fabrication capacity shares from the SIA/BCG 2024 report. For country-level CI,
the script uses 2024-2025 Electricity Maps hourly lifecycle CI snapshots in the
data directory. Europe is approximated by the 2024-2025 average of OWID European
country annual lifecycle CI values. Other uses the OWID World average.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


TABLE1_CAPACITY_SHARE_2022 = {
    "<10nm Logic": {
        "US": 0.0,
        "China": 0.0,
        "Taiwan": 69.0,
        "Korea": 31.0,
        "Japan": 0.0,
        "Europe": 0.0,
        "Other": 0.0,
    },
    "10-22nm Logic": {
        "US": 28.0,
        "China": 6.0,
        "Taiwan": 40.0,
        "Korea": 4.0,
        "Japan": 0.0,
        "Europe": 13.0,
        "Other": 8.0,
    },
    "28nm+ Logic": {
        "US": 8.0,
        "China": 33.0,
        "Taiwan": 30.0,
        "Korea": 5.0,
        "Japan": 10.0,
        "Europe": 4.0,
        "Other": 9.0,
    },
    "Memory(DRAM)": {
        "US": 3.0,
        "China": 18.0,
        "Taiwan": 20.0,
        "Korea": 52.0,
        "Japan": 7.0,
        "Europe": 0.0,
        "Other": 0.0,
    },
    "Storage(NAND)": {
        "US": 3.0,
        "China": 26.0,
        "Taiwan": 4.0,
        "Korea": 30.0,
        "Japan": 30.0,
        "Europe": 0.0,
        "Other": 7.0,
    },
}

SNAPSHOT_REGION_CODES = {
    "US": "US",
    "China": "CN",
    "Taiwan": "TW",
    "Korea": "KR",
    "Japan": "JP",
}

YEARS = (2024, 2025)
FIGURE_WIDTH = 900.0
PANEL_HEIGHT = 176.0
PLOT_LEFT = 142.0
PLOT_RIGHT = 32.0
PLOT_TOP = 24.0
PLOT_BOTTOM = 104.0
PANEL_GAP = 62.0
TICK_FONT_SIZE = 22.0
LABEL_FONT_SIZE = 28.0
PANEL_TITLE_FONT_SIZE = 26.0
COLORS = {
    "<10nm Logic": "#214A9A",
    "10-22nm Logic": "#238B6E",
    "28nm+ Logic": "#D45A2A",
    "Memory(DRAM)": "#8E44AD",
    "Storage(NAND)": "#4D4D4D",
}
DISPLAY_LABELS = {
    "Memory(DRAM)": "Memory",
    "Storage(NAND)": "Storage",
}
TECHNOLOGY_GROUPS = {
    "processor": ("<10nm Logic", "10-22nm Logic", "28nm+ Logic"),
    "memory-storage": ("Memory(DRAM)", "Storage(NAND)"),
}
OUTPUT_STEMS = {
    "processor": "processor",
    "memory-storage": "memory_storage",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create weighted KDE plots for IC manufacturing CI."
    )
    parser.add_argument(
        "--technology-group",
        choices=sorted(TECHNOLOGY_GROUPS),
        default="processor",
        help="Technology rows from Table 1 to plot.",
    )
    parser.add_argument("--data-dir", default="data")
    parser.add_argument(
        "--owid",
        default="data/carbon-intensity-electricity-owid.csv",
        help="OWID lifecycle CI CSV used for Europe and Other fallback samples.",
    )
    parser.add_argument(
        "--out-svg",
        default=None,
    )
    parser.add_argument(
        "--out-pdf",
        default=None,
    )
    parser.add_argument(
        "--out-png",
        default=None,
    )
    parser.add_argument(
        "--out-density-csv",
        default=None,
    )
    parser.add_argument(
        "--out-samples-csv",
        default=None,
    )
    parser.add_argument("--sample-size", type=int, default=20000)
    parser.add_argument("--grid-points", type=int, default=650)
    parser.add_argument("--hist-bins", type=int, default=44)
    parser.add_argument("--bandwidth-scale", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=2027)
    return parser.parse_args()


def resolve_output_paths(args: argparse.Namespace) -> Dict[str, Path]:
    stem = OUTPUT_STEMS[args.technology_group]
    return {
        "svg": Path(args.out_svg or f"Figures/{stem}_manufacturing_ci_kde_2024_2025.svg"),
        "pdf": Path(args.out_pdf or f"Figures/{stem}_manufacturing_ci_kde_2024_2025.pdf"),
        "png": Path(args.out_png or f"Figures/{stem}_manufacturing_ci_kde_2024_2025.png"),
        "density_csv": Path(args.out_density_csv or f"data/{stem}_manufacturing_ci_kde_2024_2025.csv"),
        "samples_csv": Path(args.out_samples_csv or f"data/{stem}_manufacturing_ci_samples_2024_2025.csv"),
    }


def find_column(fieldnames: Sequence[str], preferred: Sequence[str]) -> str:
    lower_to_original = {name.lower(): name for name in fieldnames}
    for name in preferred:
        if name.lower() in lower_to_original:
            return lower_to_original[name.lower()]
    raise KeyError(", ".join(preferred))


def read_snapshot_ci(data_dir: Path, region: str) -> List[float]:
    code = SNAPSHOT_REGION_CODES[region]
    values: List[float] = []
    ci_column = "Carbon intensity gCO₂eq/kWh (Life cycle)"
    for year in YEARS:
        path = data_dir / f"snapshots_2026-02-10_{code}-{year}-hourly.csv"
        if not path.exists():
            raise SystemExit(f"Missing hourly CI snapshot: {path}")
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise SystemExit(f"CSV has no header: {path}")
            if ci_column not in reader.fieldnames:
                raise SystemExit(f"Missing lifecycle CI column in {path}")
            for row in reader:
                try:
                    value = float(row.get(ci_column, ""))
                except ValueError:
                    continue
                if math.isfinite(value):
                    values.append(value)
    if not values:
        raise SystemExit(f"No CI values read for {region}")
    return values


def read_owid_values(path: Path) -> Tuple[List[float], List[float]]:
    europe_by_year: Dict[int, List[float]] = {year: [] for year in YEARS}
    world_values: List[float] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise SystemExit(f"CSV has no header: {path}")
        entity_col = find_column(reader.fieldnames, ("Entity",))
        year_col = find_column(reader.fieldnames, ("Year",))
        ci_col = find_column(reader.fieldnames, ("Carbon intensity of electricity per kWh",))
        region_col = find_column(reader.fieldnames, ("World region according to OWID",))
        code_col = find_column(reader.fieldnames, ("Code",))
        for row in reader:
            try:
                year = int(row.get(year_col, ""))
                value = float(row.get(ci_col, ""))
            except ValueError:
                continue
            if year not in YEARS or not math.isfinite(value):
                continue
            entity = row.get(entity_col, "")
            code = row.get(code_col, "")
            region = row.get(region_col, "")
            if entity == "World":
                world_values.append(value)
            elif region == "Europe" and code:
                europe_by_year[year].append(value)

    europe_values: List[float] = []
    for year in YEARS:
        values = europe_by_year[year]
        if not values:
            raise SystemExit(f"No OWID Europe values for {year}")
        europe_values.append(sum(values) / len(values))
    if len(world_values) != len(YEARS):
        raise SystemExit("Expected OWID World values for 2024 and 2025")
    return europe_values, world_values


def read_ci_by_region(data_dir: Path, owid_path: Path) -> Dict[str, List[float]]:
    by_region = {
        region: read_snapshot_ci(data_dir, region)
        for region in SNAPSHOT_REGION_CODES
    }
    europe_values, world_values = read_owid_values(owid_path)
    by_region["Europe"] = europe_values
    by_region["Other"] = world_values
    return by_region


def normalized_weights(shares: Dict[str, float]) -> Dict[str, float]:
    positive = {region: share for region, share in shares.items() if share > 0}
    total = sum(positive.values())
    if total <= 0:
        raise ValueError("No positive weights.")
    return {region: share / total for region, share in positive.items()}


def weighted_sample(
    by_region: Dict[str, List[float]],
    weights: Dict[str, float],
    sample_size: int,
    seed: int,
) -> List[Tuple[str, float]]:
    rng = random.Random(seed)
    cumulative: List[Tuple[float, str]] = []
    running = 0.0
    for region in weights:
        running += weights[region]
        cumulative.append((running, region))

    samples: List[Tuple[str, float]] = []
    for _ in range(sample_size):
        draw = rng.random()
        selected = cumulative[-1][1]
        for limit, region in cumulative:
            if draw <= limit:
                selected = region
                break
        samples.append((selected, rng.choice(by_region[selected])))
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


def make_grid(values_by_tech: Dict[str, Sequence[float]], points: int) -> List[float]:
    all_values = [value for values in values_by_tech.values() for value in values]
    lower = min(all_values)
    upper = max(all_values)
    span = upper - lower
    lower = max(0.0, lower - 0.08 * span)
    upper = upper + 0.08 * span
    step = (upper - lower) / (points - 1)
    return [lower + i * step for i in range(points)]


def histogram_density(values: Sequence[float], x_min: float, x_max: float, bins: int) -> List[Tuple[float, float, float]]:
    width = (x_max - x_min) / bins
    counts = [0] * bins
    for value in values:
        idx = int((value - x_min) / width)
        if idx < 0:
            continue
        if idx >= bins:
            idx = bins - 1
        counts[idx] += 1
    return [
        (x_min + i * width, x_min + (i + 1) * width, count / (len(values) * width))
        for i, count in enumerate(counts)
    ]


def panel_y_max(density: Sequence[float], histogram: Sequence[Tuple[float, float, float]]) -> float:
    hist_max = max((height for _, _, height in histogram), default=0.0)
    return max(max(density), hist_max) * 1.14


def sample_counts(samples: Sequence[Tuple[str, float]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for region, _ in samples:
        counts[region] = counts.get(region, 0) + 1
    return counts


def write_density_csv(
    path: Path,
    grid: Sequence[float],
    densities: Dict[str, Sequence[float]],
    bandwidths: Dict[str, float],
    counts: Dict[str, Dict[str, int]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["technology", "carbonIntensity", "kdeDensity", "bandwidth", "sampleCounts"])
        for tech, density in densities.items():
            count_summary = ";".join(f"{k}:{v}" for k, v in sorted(counts[tech].items()))
            for x, y in zip(grid, density):
                writer.writerow([tech, f"{x:.6f}", f"{y:.12g}", f"{bandwidths[tech]:.6f}", count_summary])


def write_samples_csv(path: Path, samples_by_tech: Dict[str, Sequence[Tuple[str, float]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["technology", "region", "carbonIntensity"])
        for tech, samples in samples_by_tech.items():
            for region, value in samples:
                writer.writerow([tech, region, f"{value:.6f}"])


def svg_path(points: Sequence[Tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    commands = [f"M {head[0]:.2f} {head[1]:.2f}"]
    commands.extend(f"L {x:.2f} {y:.2f}" for x, y in tail)
    return " ".join(commands)


def svg_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def display_label(technology: str) -> str:
    return DISPLAY_LABELS.get(technology, technology)


def figure_height(panel_count: int) -> float:
    return PLOT_TOP + PLOT_BOTTOM + panel_count * PANEL_HEIGHT + (panel_count - 1) * PANEL_GAP


def build_layout(panel_count: int) -> Tuple[float, float, float, List[Tuple[float, float]]]:
    plot_w = FIGURE_WIDTH - PLOT_LEFT - PLOT_RIGHT
    plot_h = PANEL_HEIGHT
    panels = []
    y = PLOT_TOP
    for _ in range(panel_count):
        panels.append((PLOT_LEFT, y))
        y += plot_h + PANEL_GAP
    return plot_w, plot_h, figure_height(panel_count), panels


def write_svg(
    path: Path,
    grid: Sequence[float],
    densities: Dict[str, Sequence[float]],
    samples_by_tech: Dict[str, Sequence[Tuple[str, float]]],
    hist_bins: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_h, panels = build_layout(len(densities))
    x_min, x_max = min(grid), max(grid)
    x_ticks = [200, 300, 400, 500, 600, 700, 800]

    def xmap(value: float) -> float:
        return PLOT_LEFT + (value - x_min) / (x_max - x_min) * plot_w

    def ymap(value: float, panel_top: float, y_max: float) -> float:
        return panel_top + plot_h - value / y_max * plot_h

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

    for (tech, density), (_, panel_top) in zip(densities.items(), panels):
        color = COLORS[tech]
        values = [value for _, value in samples_by_tech[tech]]
        histogram = histogram_density(values, x_min, x_max, hist_bins)
        y_max = panel_y_max(density, histogram)
        y_ticks = [0.0, y_max / 2.0, y_max]
        points = [(xmap(x), ymap(y, panel_top, y_max)) for x, y in zip(grid, density)]
        fill_points = [(xmap(grid[0]), ymap(0.0, panel_top, y_max))] + points + [(xmap(grid[-1]), ymap(0.0, panel_top, y_max))]
        lines.append(f'<path d="{svg_path(fill_points)} Z" fill="{color}" opacity="0.13" stroke="none"/>')
        for left, right, height in histogram:
            x = xmap(left)
            y = ymap(height, panel_top, y_max)
            width = max(0.0, xmap(right) - x - 0.8)
            bar_height = panel_top + plot_h - y
            lines.append(
                f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{bar_height:.2f}" '
                f'fill="{color}" opacity="0.23" stroke="none"/>'
            )
        lines.append(f'<path d="{svg_path(points)}" fill="none" stroke="{color}" stroke-width="3.4"/>')
        lines.append(
            f'<rect x="{PLOT_LEFT}" y="{panel_top:.2f}" width="{plot_w:.2f}" height="{plot_h:.2f}" '
            'fill="none" stroke="#111111" stroke-width="1.1"/>'
        )
        lines.append(f'<text class="panel" x="{PLOT_LEFT + 10:.1f}" y="{panel_top + 30:.1f}">{svg_escape(display_label(tech))}</text>')
        for tick in y_ticks:
            y = ymap(tick, panel_top, y_max)
            lines.append(f'<text class="tick" x="{PLOT_LEFT - 10}" y="{y + 7:.1f}" text-anchor="end">{tick:.4f}</text>')
        for tick in x_ticks:
            if x_min <= tick <= x_max:
                x = xmap(tick)
                lines.append(f'<line x1="{x:.2f}" x2="{x:.2f}" y1="{panel_top + plot_h:.2f}" y2="{panel_top + plot_h + 8:.2f}" stroke="#111111" stroke-width="1.1"/>')
                lines.append(f'<text class="tick" x="{x:.2f}" y="{panel_top + plot_h + 29:.1f}" text-anchor="middle">{tick}</text>')

    lines.append(
        f'<text class="label" x="{FIGURE_WIDTH / 2:.1f}" y="{fig_h - 24}" text-anchor="middle">Carbon Intensity (g/kWh)</text>'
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


def hex_to_rgb(color: str) -> Tuple[float, float, float]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def write_pdf(
    path: Path,
    grid: Sequence[float],
    densities: Dict[str, Sequence[float]],
    samples_by_tech: Dict[str, Sequence[Tuple[str, float]]],
    hist_bins: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    plot_w, plot_h, fig_h, panels = build_layout(len(densities))
    x_min, x_max = min(grid), max(grid)
    x_ticks = [200, 300, 400, 500, 600, 700, 800]
    commands: List[str] = [f"1 1 1 rg 0 0 {FIGURE_WIDTH:.2f} {fig_h:.2f} re f"]

    def pdf_y(svg_y: float) -> float:
        return fig_h - svg_y

    def xmap(value: float) -> float:
        return PLOT_LEFT + (value - x_min) / (x_max - x_min) * plot_w

    def ymap_svg(value: float, panel_top: float, y_max: float) -> float:
        return panel_top + plot_h - value / y_max * plot_h

    def draw_text(text: str, x_svg: float, y_svg: float, size: float, align: str = "left") -> None:
        x = x_svg
        if align == "center":
            x -= approximate_text_width(text, size) / 2.0
        elif align == "right":
            x -= approximate_text_width(text, size)
        commands.append(f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {pdf_y(y_svg):.2f} Td ({pdf_escape(text)}) Tj ET")

    for (tech, density), (_, panel_top) in zip(densities.items(), panels):
        r, g, b = hex_to_rgb(COLORS[tech])
        values = [value for _, value in samples_by_tech[tech]]
        histogram = histogram_density(values, x_min, x_max, hist_bins)
        y_max = panel_y_max(density, histogram)
        y_ticks = [0.0, y_max / 2.0, y_max]
        fill_points = (
            [(xmap(grid[0]), pdf_y(ymap_svg(0.0, panel_top, y_max)))]
            + [(xmap(x), pdf_y(ymap_svg(y, panel_top, y_max))) for x, y in zip(grid, density)]
            + [(xmap(grid[-1]), pdf_y(ymap_svg(0.0, panel_top, y_max)))]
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
            bar_x = xmap(left)
            bar_w = max(0.0, xmap(right) - bar_x - 0.8)
            bar_top = ymap_svg(height, panel_top, y_max)
            bar_bottom = ymap_svg(0.0, panel_top, y_max)
            commands.append(
                f"{rh:.4f} {gh:.4f} {bh:.4f} rg "
                f"{bar_x:.2f} {pdf_y(bar_bottom):.2f} {bar_w:.2f} {bar_bottom - bar_top:.2f} re f"
            )
        commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 3.4 w")
        points = [(xmap(x), pdf_y(ymap_svg(y, panel_top, y_max))) for x, y in zip(grid, density)]
        first, *rest = points
        path_commands = [f"{first[0]:.2f} {first[1]:.2f} m"]
        path_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest)
        path_commands.append("S")
        commands.append(" ".join(path_commands))
        commands.append(
            "0 0 0 RG 1.1 w "
            f"{PLOT_LEFT:.2f} {pdf_y(panel_top + plot_h):.2f} {plot_w:.2f} {plot_h:.2f} re S"
        )
        draw_text(display_label(tech), PLOT_LEFT + 10, panel_top + 30, PANEL_TITLE_FONT_SIZE)
        for tick in y_ticks:
            draw_text(f"{tick:.4f}", PLOT_LEFT - 10, ymap_svg(tick, panel_top, y_max) + 7, TICK_FONT_SIZE, "right")
        for tick in x_ticks:
            if x_min <= tick <= x_max:
                x = xmap(tick)
                commands.append(f"0 0 0 RG 1.1 w {x:.2f} {pdf_y(panel_top + plot_h + 8):.2f} m {x:.2f} {pdf_y(panel_top + plot_h):.2f} l S")
                draw_text(str(tick), x, panel_top + plot_h + 29, TICK_FONT_SIZE, "center")

    draw_text("Carbon Intensity (g/kWh)", FIGURE_WIDTH / 2, fig_h - 24, LABEL_FONT_SIZE, "center")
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


def write_png_from_pdf(pdf_path: Path, png_path: Path) -> None:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return
    png_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    image = pdf[0].render(scale=2.5).to_pil()
    image.save(str(png_path))
    if not png_path.exists() or png_path.stat().st_size == 0:
        raise SystemExit(f"Failed to write non-empty PNG: {png_path}")


def main() -> int:
    args = parse_args()
    output_paths = resolve_output_paths(args)
    by_region = read_ci_by_region(Path(args.data_dir), Path(args.owid))
    selected_technologies = TECHNOLOGY_GROUPS[args.technology_group]

    samples_by_tech: Dict[str, List[Tuple[str, float]]] = {}
    values_by_tech: Dict[str, List[float]] = {}
    weights_by_tech: Dict[str, Dict[str, float]] = {}
    for index, tech in enumerate(selected_technologies):
        shares = TABLE1_CAPACITY_SHARE_2022[tech]
        weights = normalized_weights(shares)
        weights_by_tech[tech] = weights
        samples = weighted_sample(by_region, weights, args.sample_size, args.seed + index)
        samples_by_tech[tech] = samples
        values_by_tech[tech] = [value for _, value in samples]

    grid = make_grid(values_by_tech, args.grid_points)
    densities: Dict[str, List[float]] = {}
    bandwidths: Dict[str, float] = {}
    counts: Dict[str, Dict[str, int]] = {}
    for tech, values in values_by_tech.items():
        bandwidth = silverman_bandwidth(values, args.bandwidth_scale)
        bandwidths[tech] = bandwidth
        densities[tech] = gaussian_kde(values, grid, bandwidth)
        counts[tech] = sample_counts(samples_by_tech[tech])

    write_density_csv(output_paths["density_csv"], grid, densities, bandwidths, counts)
    write_samples_csv(output_paths["samples_csv"], samples_by_tech)
    write_svg(output_paths["svg"], grid, densities, samples_by_tech, args.hist_bins)
    write_pdf(output_paths["pdf"], grid, densities, samples_by_tech, args.hist_bins)
    write_png_from_pdf(output_paths["pdf"], output_paths["png"])

    print("Wrote:")
    print(f"  {output_paths['svg']}")
    print(f"  {output_paths['pdf']}")
    print(f"  {output_paths['png']}")
    print(f"  {output_paths['density_csv']}")
    print(f"  {output_paths['samples_csv']}")
    for tech in selected_technologies:
        normalized = ", ".join(
            f"{region}={weight * 100:.2f}%"
            for region, weight in weights_by_tech[tech].items()
        )
        print(f"{tech}: {normalized}; bandwidth={bandwidths[tech]:.3f}; counts={counts[tech]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
