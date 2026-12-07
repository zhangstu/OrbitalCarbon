#!/usr/bin/env python3
"""Build a production-weighted sampled KDE for solar manufacturing CI.

This script intentionally uses only the Python standard library. It reads a
standardized Electricity Maps CSV, samples one year of CI points using the Table
2 production shares for China, India, the United States, Vietnam, and Other,
then runs KDE on the sampled CI values.
"""

from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


TABLE2_SOLAR_PRODUCTION_SHARE = {
    "China": 86.4,
    "India": 3.3,
    "United States": 3.2,
    "Vietnam": 2.7,
    "Other": 4.4,
}
FIGURE_WIDTH = 900.0
FIGURE_HEIGHT = 380.0
PLOT_LEFT = 142.0
PLOT_RIGHT = 32.0
PLOT_TOP = 24.0
PLOT_BOTTOM = 104.0
TICK_FONT_SIZE = 22.0
LABEL_FONT_SIZE = 28.0
PANEL_TITLE_FONT_SIZE = 26.0
SOLAR_COLOR = "#C58A00"
COLORS = {
    "China": "#2F6BFF",
    "India": "#D95F02",
    "United States": "#1B9E77",
    "Vietnam": "#7570B3",
    "Other": "#E6AB02",
    "Weighted solar manufacturing CI": SOLAR_COLOR,
}
DISPLAY_LABELS = {
    "China": "China",
    "India": "India",
    "United States": "US",
    "Vietnam": "Vietnam",
    "Other": "Other",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a weighted KDE plot for solar manufacturing CI."
    )
    parser.add_argument(
        "--input",
        default="data/electricitymaps/electricitymaps_ci_2025_combined_with_other.csv",
        help="Combined Electricity Maps CI CSV.",
    )
    parser.add_argument("--out-svg", default="Figures/solar_manufacturing_ci_kde_2025.svg")
    parser.add_argument("--out-pdf", default="Figures/solar_manufacturing_ci_kde_2025.pdf")
    parser.add_argument("--out-png", default="Figures/solar_manufacturing_ci_kde_2025.png")
    parser.add_argument("--out-density-csv", default="data/solar_manufacturing_ci_kde_2025.csv")
    parser.add_argument("--out-samples-csv", default="data/solar_manufacturing_ci_samples_2025.csv")
    parser.add_argument("--grid-points", type=int, default=600)
    parser.add_argument("--hist-bins", type=int, default=36)
    parser.add_argument(
        "--sample-size",
        type=int,
        default=8760,
        help="Number of production-weighted CI points to sample; 8760 is one non-leap year of hourly points.",
    )
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument(
        "--bandwidth-scale",
        type=float,
        default=1.0,
        help="Multiplier applied to Silverman's rule-of-thumb bandwidth.",
    )
    return parser.parse_args()


def find_column(fieldnames: Sequence[str], preferred: Sequence[str]) -> str:
    lower_to_original = {name.lower(): name for name in fieldnames}
    for name in preferred:
        if name.lower() in lower_to_original:
            return lower_to_original[name.lower()]
    raise KeyError(", ".join(preferred))


def find_carbon_intensity_column(fieldnames: Sequence[str]) -> str:
    for name in ("carbonIntensity", "carbon_intensity", "carbonIntensityLifeCycle"):
        for fieldname in fieldnames:
            if fieldname.lower() == name.lower():
                return fieldname
    for fieldname in fieldnames:
        lowered = fieldname.lower()
        if "carbon intensity" in lowered and "life cycle" in lowered:
            return fieldname
    for fieldname in fieldnames:
        lowered = fieldname.lower()
        if "carbon intensity" in lowered and "direct" in lowered:
            return fieldname
    raise KeyError("carbonIntensity")


def read_ci_by_country(path: Path) -> Dict[str, List[float]]:
    if not path.exists():
        raise SystemExit(
            f"Input CSV not found: {path}. Run download_electricitymaps_ci.py first."
        )
    by_country: Dict[str, List[float]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise SystemExit(f"Input CSV has no header: {path}")
        try:
            country_column = find_column(reader.fieldnames, ("country", "Country"))
            ci_column = find_carbon_intensity_column(reader.fieldnames)
        except KeyError as exc:
            raise SystemExit(f"Input CSV is missing required column: {exc}") from exc
        for row in reader:
            country = row.get(country_column, "").strip()
            if country not in TABLE2_SOLAR_PRODUCTION_SHARE:
                continue
            try:
                value = float(row.get(ci_column, ""))
            except ValueError:
                continue
            if math.isfinite(value):
                by_country.setdefault(country, []).append(value)
    return by_country


def normalized_weights(countries: Iterable[str]) -> Dict[str, float]:
    selected = {country: TABLE2_SOLAR_PRODUCTION_SHARE[country] for country in countries}
    total = sum(selected.values())
    if total <= 0:
        raise ValueError("No positive Table 2 weights found for available countries.")
    return {country: share / total for country, share in selected.items()}


def silverman_bandwidth(values: Sequence[float], scale: float) -> float:
    if len(values) < 2:
        raise ValueError("KDE requires at least two sampled observations.")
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


def weighted_sample(
    by_country: Dict[str, List[float]],
    weights: Dict[str, float],
    sample_size: int,
    seed: int,
) -> List[Tuple[str, float]]:
    rng = random.Random(seed)
    countries = list(weights)
    cumulative: List[Tuple[float, str]] = []
    running = 0.0
    for country in countries:
        running += weights[country]
        cumulative.append((running, country))

    samples: List[Tuple[str, float]] = []
    for _ in range(sample_size):
        draw = rng.random()
        chosen = cumulative[-1][1]
        for limit, country in cumulative:
            if draw <= limit:
                chosen = country
                break
        samples.append((chosen, rng.choice(by_country[chosen])))
    return samples


def write_density_csv(
    path: Path,
    grid: Sequence[float],
    sampled_density: Sequence[float],
    weights: Dict[str, float],
    sample_counts: Dict[str, int],
    sample_size: int,
    bandwidth: float,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "carbonIntensity",
        "sampledKdeDensity",
        "sampleSize",
        "sampleBandwidth",
        "countrySampleCounts",
        "bandwidth",
    ]
    count_summary = ";".join(
        f"{country}:{sample_counts.get(country, 0)}"
        for country in sorted(weights)
    )
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for i, point in enumerate(grid):
            writer.writerow(
                {
                    "carbonIntensity": f"{point:.6f}",
                    "sampledKdeDensity": f"{sampled_density[i]:.12g}",
                    "sampleSize": str(sample_size),
                    "sampleBandwidth": f"{bandwidth:.6f}",
                    "countrySampleCounts": count_summary,
                    "bandwidth": f"{bandwidth:.6f}",
                }
            )


def write_samples_csv(path: Path, samples: Sequence[Tuple[str, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["country", "carbonIntensity"])
        for country, value in samples:
            writer.writerow([country, f"{value:.6f}"])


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
    total = len(values)
    return [
        (x_min + i * width, x_min + (i + 1) * width, count / (total * width))
        for i, count in enumerate(counts)
    ]


def write_svg(
    path: Path,
    grid: Sequence[float],
    sampled_density: Sequence[float],
    samples: Sequence[Tuple[str, float]],
    hist_bins: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = FIGURE_WIDTH, FIGURE_HEIGHT
    left, right, top, bottom = PLOT_LEFT, PLOT_RIGHT, PLOT_TOP, PLOT_BOTTOM
    plot_w = width - left - right
    plot_h = height - top - bottom
    x_min, x_max = min(grid), max(grid)
    sample_values = [value for _, value in samples]
    hist = histogram_density(sample_values, x_min, x_max, hist_bins)
    y_max = max(max(sampled_density), max(density for _, _, density in hist))
    y_max *= 1.14

    def xmap(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_w

    def ymap(value: float) -> float:
        return top + plot_h - (value / y_max) * plot_h

    x_ticks = [200, 300, 400, 500, 600, 700, 800]
    y_ticks = [0.0, y_max / 2.0, y_max]

    weighted_points = [(xmap(x), ymap(y)) for x, y in zip(grid, sampled_density)]
    fill_points = [(xmap(grid[0]), ymap(0.0))] + weighted_points + [(xmap(grid[-1]), ymap(0.0))]
    color = COLORS["Weighted solar manufacturing CI"]

    lines = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.6f}" '
            f'height="{height:.6f}" viewBox="0 0 {width:.6f} {height:.6f}">'
        ),
        "<style>",
        "text { font-family: Helvetica, Arial, sans-serif; fill: #202020; }",
        f".panel {{ font-size: {PANEL_TITLE_FONT_SIZE}px; font-weight: 700; }}",
        f".tick {{ font-size: {TICK_FONT_SIZE}px; }}",
        f".label {{ font-size: {LABEL_FONT_SIZE}px; }}",
        "</style>",
        f'<rect x="0" y="0" width="{width:.6f}" height="{height:.6f}" fill="#FFFFFF"/>',
    ]

    lines.append(f'<path d="{svg_path(fill_points)} Z" fill="{color}" opacity="0.13" stroke="none"/>')

    for x0, x1, density in hist:
        x = xmap(x0)
        bar_w = max(0.0, xmap(x1) - x - 0.8)
        y = ymap(density)
        bar_h = ymap(0.0) - y
        lines.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_w:.2f}" height="{bar_h:.2f}" '
            f'fill="{color}" opacity="0.23" stroke="none"/>'
        )

    lines.append(
        f'<path d="{svg_path(weighted_points)}" fill="none" '
        f'stroke="{color}" stroke-width="3.4"/>'
    )
    lines.append(
        f'<rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" '
        'fill="none" stroke="#111111" stroke-width="1.1"/>'
    )
    lines.append(f'<text class="panel" x="{left + 10:.1f}" y="{top + 30:.1f}">Solar</text>')

    for tick in y_ticks:
        y = ymap(tick)
        lines.append(f'<text class="tick" x="{left - 10}" y="{y + 7:.1f}" text-anchor="end">{tick:.4f}</text>')
    for tick in x_ticks:
        if x_min <= tick <= x_max:
            x = xmap(tick)
            lines.append(f'<line x1="{x:.2f}" x2="{x:.2f}" y1="{top + plot_h:.2f}" y2="{top + plot_h + 8:.2f}" stroke="#111111" stroke-width="1.1"/>')
            lines.append(f'<text class="tick" x="{x:.2f}" y="{top + plot_h + 29:.1f}" text-anchor="middle">{tick}</text>')

    lines.append(
        f'<text class="label" x="{left + plot_w / 2:.2f}" y="{height - 24}" text-anchor="middle">'
        "Carbon Intensity (g/kWh)</text>"
    )
    lines.append(
        f'<text class="label" x="38" y="{top + plot_h / 2:.2f}" text-anchor="middle" '
        f'transform="rotate(-90 38 {top + plot_h / 2:.2f})">Probability density</text>'
    )
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def approximate_text_width(text: str, font_size: float) -> float:
    return len(text) * font_size * 0.52


def write_pdf(
    path: Path,
    grid: Sequence[float],
    sampled_density: Sequence[float],
    samples: Sequence[Tuple[str, float]],
    hist_bins: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = FIGURE_WIDTH, FIGURE_HEIGHT
    left, right, top, bottom = PLOT_LEFT, PLOT_RIGHT, PLOT_TOP, PLOT_BOTTOM
    plot_w = width - left - right
    plot_h = height - top - bottom
    x_min, x_max = min(grid), max(grid)
    sample_values = [value for _, value in samples]
    hist = histogram_density(sample_values, x_min, x_max, hist_bins)
    y_max = max(max(sampled_density), max(density for _, _, density in hist)) * 1.14

    def xmap(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_w

    def ymap_svg(value: float) -> float:
        return top + plot_h - (value / y_max) * plot_h

    def pdf_y(svg_y: float) -> float:
        return height - svg_y

    commands: List[str] = [
        f"1 1 1 rg 0 0 {width:.6f} {height:.6f} re f",
    ]

    x_ticks = [200, 300, 400, 500, 600, 700, 800]
    y_ticks = [0.0, y_max / 2.0, y_max]
    r, g, b = hex_to_rgb(COLORS["Weighted solar manufacturing CI"])

    fill_points = (
        [(xmap(grid[0]), pdf_y(ymap_svg(0.0)))]
        + [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(grid, sampled_density)]
        + [(xmap(grid[-1]), pdf_y(ymap_svg(0.0)))]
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

    for x0, x1, density in hist:
        x = xmap(x0)
        bar_w = max(0.0, xmap(x1) - x - 0.8)
        y_top = ymap_svg(density)
        bar_h = ymap_svg(0.0) - y_top
        commands.append(
            f"{rh:.4f} {gh:.4f} {bh:.4f} rg "
            f"{x:.2f} {pdf_y(y_top + bar_h):.2f} {bar_w:.2f} {bar_h:.2f} re f"
        )

    commands.append(f"{r:.4f} {g:.4f} {b:.4f} RG 3.4 w")
    points = [(xmap(x), pdf_y(ymap_svg(y))) for x, y in zip(grid, sampled_density)]
    first, *rest = points
    path_commands = [f"{first[0]:.2f} {first[1]:.2f} m"]
    path_commands.extend(f"{x:.2f} {y:.2f} l" for x, y in rest)
    path_commands.append("S")
    commands.append(" ".join(path_commands))

    commands.append(
        "0 0 0 RG 1.1 w "
        f"{left:.2f} {pdf_y(height - bottom):.2f} {plot_w:.2f} {plot_h:.2f} re S"
    )

    def draw_text(text: str, x_svg: float, y_svg: float, size: float, align: str = "left") -> None:
        x = x_svg
        if align == "center":
            x -= approximate_text_width(text, size) / 2.0
        elif align == "right":
            x -= approximate_text_width(text, size)
        y = pdf_y(y_svg)
        commands.append(f"0 0 0 rg BT /F1 {size:.1f} Tf {x:.2f} {y:.2f} Td ({pdf_escape(text)}) Tj ET")

    for tick in y_ticks:
        draw_text(f"{tick:.4f}", left - 10, ymap_svg(tick) + 7, TICK_FONT_SIZE, "right")
    for tick in x_ticks:
        if x_min <= tick <= x_max:
            x = xmap(tick)
            commands.append(f"0 0 0 RG 1.1 w {x:.2f} {pdf_y(top + plot_h + 8):.2f} m {x:.2f} {pdf_y(top + plot_h):.2f} l S")
            draw_text(str(tick), x, top + plot_h + 29, TICK_FONT_SIZE, "center")

    draw_text("Solar", left + 10, top + 30, PANEL_TITLE_FONT_SIZE)

    draw_text(
        "Carbon Intensity (g/kWh)",
        left + plot_w / 2,
        height - 24,
        LABEL_FONT_SIZE,
        "center",
    )

    y_label = "Probability density"
    label_width = approximate_text_width(y_label, LABEL_FONT_SIZE)
    center_x = 38.0
    center_y = pdf_y(top + plot_h / 2)
    commands.append(
        f"0 0 0 rg BT /F1 {LABEL_FONT_SIZE:.1f} Tf "
        f"0 1 -1 0 {center_x:.2f} {center_y - label_width / 2:.2f} Tm "
        f"({pdf_escape(y_label)}) Tj ET"
    )

    content = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {width:.6f} {height:.6f}] "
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
    ci_by_country = read_ci_by_country(Path(args.input))
    missing = [country for country in TABLE2_SOLAR_PRODUCTION_SHARE if country not in ci_by_country]
    if missing:
        raise SystemExit(
            "Missing CI data for: "
            + ", ".join(missing)
            + f". Run download_electricitymaps_ci.py first or check {args.input}."
        )

    weights = normalized_weights(ci_by_country)
    samples = weighted_sample(ci_by_country, weights, args.sample_size, args.seed)
    sample_counts: Dict[str, int] = {}
    for country, _ in samples:
        sample_counts[country] = sample_counts.get(country, 0) + 1
    sample_values = [value for _, value in samples]
    grid = make_grid(sample_values, args.grid_points)
    bandwidth = silverman_bandwidth(sample_values, args.bandwidth_scale)
    sampled_density = gaussian_kde(sample_values, grid, bandwidth)

    write_density_csv(
        Path(args.out_density_csv),
        grid,
        sampled_density,
        weights,
        sample_counts,
        args.sample_size,
        bandwidth,
    )
    write_samples_csv(Path(args.out_samples_csv), samples)
    write_svg(
        Path(args.out_svg),
        grid,
        sampled_density,
        samples,
        args.hist_bins,
    )
    write_pdf(
        Path(args.out_pdf),
        grid,
        sampled_density,
        samples,
        args.hist_bins,
    )
    write_png_from_pdf(Path(args.out_pdf), Path(args.out_png))
    print(f"Wrote {args.out_svg}")
    print(f"Wrote {args.out_pdf}")
    print(f"Wrote {args.out_png}")
    print(f"Wrote {args.out_density_csv}")
    print(f"Wrote {args.out_samples_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
