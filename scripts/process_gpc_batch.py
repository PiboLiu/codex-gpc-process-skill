#!/usr/bin/env python3
"""Process one GPC folder: plot curves, extract Mn/Mw, and write a summary."""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
from pathlib import Path

from pypdf import PdfReader

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import plot_gpc_curve as plotter  # noqa: E402


DISTRIBUTION_MARKER = "\u540d\u79f0"
SUMMARY_HEADER = "\u591a\u5206\u6563\u6027"
PEAK_TABLE_MARKER = "\u5cf0\u8868"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Process a GPC batch folder.")
    parser.add_argument("folder", help="Folder containing .arw files and same-stem .pdf reports.")
    parser.add_argument("--x-min", type=float, default=None, help="Explicit x-min.")
    parser.add_argument("--x-max", type=float, default=None, help="Explicit x-max.")
    parser.add_argument(
        "--left-margin",
        type=float,
        default=5.0,
        help="Window margin before the earliest peak when inferring x-range.",
    )
    parser.add_argument(
        "--right-margin",
        type=float,
        default=5.0,
        help="Window margin after the latest peak when inferring x-range.",
    )
    parser.add_argument("--dpi", type=int, default=600, help="Plot DPI.")
    parser.add_argument("--summary-name", default=None, help="Optional summary filename override.")
    parser.add_argument("--combined-name", default=None, help="Optional combined plot filename override.")
    return parser.parse_args(argv)


def numeric_tokens(text: str) -> list[float]:
    """Extract float-like tokens from one line."""
    return [float(token) for token in re.findall(r"[-+]?\d+(?:\.\d+)?", text)]


def infer_window(raw_paths: list[Path], left_margin: float, right_margin: float) -> tuple[float, float]:
    """Infer a shared x-window from batch peak positions."""
    peak_times: list[float] = []
    t_min = None
    t_max = None

    for raw_path in raw_paths:
        times, intensities = plotter.read_two_column_text(str(raw_path))
        peak_idx = int(abs(intensities).argmax())
        peak_times.append(float(times[peak_idx]))
        local_min = float(times.min())
        local_max = float(times.max())
        t_min = local_min if t_min is None else min(t_min, local_min)
        t_max = local_max if t_max is None else max(t_max, local_max)

    if not peak_times or t_min is None or t_max is None:
        raise ValueError("Cannot infer x-window without readable raw data.")

    x_min = max(t_min, math.floor(min(peak_times) - left_margin))
    x_max = min(t_max, math.ceil(max(peak_times) + right_margin))
    if x_min >= x_max:
        raise ValueError("Inferred x-window is invalid.")
    return float(x_min), float(x_max)


def collect_distribution_markers(reader: PdfReader) -> list[dict]:
    """Collect unique distribution markers in first-seen order."""
    results: list[dict] = []
    seen: set[tuple[str, float]] = set()
    pattern = re.compile(rf"Mp:\s*(\d+(?:\.\d+)?)\s+{DISTRIBUTION_MARKER}:\s*(\d+)")

    for page in reader.pages:
        text = page.extract_text() or ""
        for mp_text, label in pattern.findall(text):
            pair = (label, float(mp_text))
            if pair in seen:
                continue
            seen.add(pair)
            results.append(
                {
                    "distribution_id": label,
                    "Mp": float(mp_text),
                }
            )

    if not results:
        results.append({"distribution_id": "1", "Mp": None})
    return results


def collect_summary_numbers(first_page_text: str) -> list[float]:
    """Collect the flattened summary numeric block after the Mn/Mw header on page 1."""
    lines = [line.strip() for line in first_page_text.splitlines() if line.strip()]
    start_idx = None
    for idx, line in enumerate(lines):
        if SUMMARY_HEADER in line:
            start_idx = idx + 1
            break
    if start_idx is None:
        raise ValueError("Could not find the page-1 summary header ending with 多分散性.")

    values: list[float] = []
    for line in lines[start_idx:]:
        if PEAK_TABLE_MARKER in line:
            break
        matches = numeric_tokens(line)
        if matches:
            values.extend(matches)

    if not values:
        raise ValueError("Could not collect summary values from page 1.")
    return values


def extract_pdf_metrics(pdf_path: Path) -> list[dict]:
    """Extract Mn/Mw and derived PDI for every detected distribution."""
    reader = PdfReader(str(pdf_path))
    distributions = collect_distribution_markers(reader)
    dist_count = len(distributions)
    first_page_text = reader.pages[0].extract_text() or ""
    values = collect_summary_numbers(first_page_text)

    if len(values) < dist_count * 2:
        raise ValueError(
            f"Not enough page-1 summary values to resolve Mn/Mw for {dist_count} distributions in {pdf_path.name}."
        )

    mn_values = values[:dist_count]
    mw_values = values[dist_count : dist_count * 2]

    metrics: list[dict] = []
    for idx, dist in enumerate(distributions):
        mn_val = float(mn_values[idx])
        mw_val = float(mw_values[idx])
        metrics.append(
            {
                "distribution_id": dist["distribution_id"],
                "Mp": dist["Mp"],
                "Mn": mn_val,
                "Mw": mw_val,
                "PDI": mw_val / mn_val if mn_val else None,
            }
        )
    return metrics


def format_metric_value(value: float | None) -> str:
    """Format Mn/Mw values compactly for legends and summaries."""
    if value is None:
        return "NA"
    if value >= 100000:
        return f"{value / 1000:.0f}k"
    if value >= 10000:
        return f"{value / 1000:.1f}k"
    return f"{value:.0f}"


def format_pdi(value: float | None) -> str:
    """Format PDI to 3 decimal places, or 'NA' if unavailable."""
    return f"{value:.3f}" if value is not None else "NA"


def build_legend_label(stem: str, metrics: list[dict]) -> str:
    """Build a plot legend from extracted metrics."""
    if not metrics:
        return f"{stem} | Mn=NA Mw=NA PDI=NA"

    if len(metrics) == 1:
        item = metrics[0]
        return (
            f"{stem} | Mn={format_metric_value(item['Mn'])} "
            f"Mw={format_metric_value(item['Mw'])} PDI={format_pdi(item['PDI'])}"
        )

    parts = []
    for item in metrics[:2]:
        parts.append(
            f"D{item['distribution_id']} Mn={format_metric_value(item['Mn'])} "
            f"Mw={format_metric_value(item['Mw'])} PDI={format_pdi(item['PDI'])}"
        )

    label = f"{stem} | " + " | ".join(parts)
    if len(metrics) > 2:
        label += " | more in summary"
    return label


def summary_filename(folder: Path, override: str | None) -> str:
    """Resolve summary filename."""
    return override if override else f"{folder.name}_MnMwPDI_summary.txt"


def combined_filename(folder: Path, raw_paths: list[Path], override: str | None) -> str:
    """Resolve combined overlay filename."""
    return override if override else f"{folder.name}_all_{len(raw_paths)}_MnMwPDI_overlay.tif"


def write_summary(
    out_path: Path,
    rows: list[dict],
    x_min: float,
    x_max: float,
    combined_plot: str,
) -> None:
    """Write a tab-separated summary."""
    header = "sample\tdistribution\tMn\tMw\tPDI\tplot\tpdf_status"
    lines = [header]
    for row in rows:
        lines.append(
            "\t".join(
                [
                    row["sample"],
                    row["distribution"],
                    row["Mn"],
                    row["Mw"],
                    row["PDI"],
                    row["plot"],
                    row["pdf_status"],
                ]
            )
        )
    lines.append(f"COMBINED\t-\t-\t-\t-\t{combined_plot}\t-")
    lines.append(f"XRANGE\t-\t-\t-\t-\t{x_min:g}-{x_max:g} min\t-")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    folder = Path(args.folder).resolve()
    if not folder.exists() or not folder.is_dir():
        print(f"[ERROR] Folder not found: {folder}", file=sys.stderr)
        return 1

    raw_paths = sorted(folder.glob("*.arw"))
    if not raw_paths:
        print(f"[ERROR] No .arw files found in: {folder}", file=sys.stderr)
        return 1

    if (args.x_min is None) != (args.x_max is None):
        print("[ERROR] Provide both --x-min and --x-max, or neither.", file=sys.stderr)
        return 1

    x_min, x_max = (
        (float(args.x_min), float(args.x_max))
        if args.x_min is not None and args.x_max is not None
        else infer_window(raw_paths, args.left_margin, args.right_margin)
    )
    if x_min >= x_max:
        print("[ERROR] Invalid x-window.", file=sys.stderr)
        return 1

    old_cwd = Path.cwd()
    rows: list[dict] = []
    datasets: list[dict] = []

    try:
        os.chdir(folder)

        for raw_path in raw_paths:
            metrics: list[dict] = []
            pdf_status = "missing"
            pdf_path = raw_path.with_suffix(".pdf")
            if pdf_path.exists():
                pdf_status = "ok"
                try:
                    metrics = extract_pdf_metrics(Path(pdf_path.name))
                except Exception as exc:  # pylint: disable=broad-except
                    pdf_status = f"parse_error:{exc}"

            dataset = plotter.process_one_file(raw_path.name, x_min=x_min, x_max=x_max, invert_signal=False)
            dataset["label"] = build_legend_label(raw_path.stem, metrics)
            single_plot = f"{raw_path.stem}_MnMwPDI.tif"
            plotter.plot_overlay(
                [dataset],
                x_min,
                x_max,
                single_plot,
                dpi=args.dpi,
                y_min=-0.05,
                y_max=1.05,
                y_auto=False,
            )
            datasets.append(dataset)

            if metrics:
                for metric in metrics:
                    rows.append(
                        {
                            "sample": raw_path.stem,
                            "distribution": f"D{metric['distribution_id']}",
                            "Mn": f"{metric['Mn']:.0f}",
                            "Mw": f"{metric['Mw']:.0f}",
                            "PDI": f"{metric['PDI']:.6f}" if metric["PDI"] is not None else "NA",
                            "plot": single_plot,
                            "pdf_status": pdf_status,
                        }
                    )
            else:
                rows.append(
                    {
                        "sample": raw_path.stem,
                        "distribution": "D1",
                        "Mn": "NA",
                        "Mw": "NA",
                        "PDI": "NA",
                        "plot": single_plot,
                        "pdf_status": pdf_status,
                    }
                )

        combined_plot = combined_filename(folder, raw_paths, args.combined_name)
        plotter.plot_overlay(
            datasets,
            x_min,
            x_max,
            combined_plot,
            dpi=args.dpi,
            y_min=-0.05,
            y_max=1.05,
            y_auto=False,
        )

        summary_path = folder / summary_filename(folder, args.summary_name)
        write_summary(summary_path, rows, x_min, x_max, combined_plot)

        print(f"[INFO] Processed {len(raw_paths)} raw files.")
        print(f"[INFO] X-range used: {x_min:g} to {x_max:g} min")
        print(f"[INFO] Combined plot saved to: {folder / combined_plot}")
        print(f"[INFO] Summary saved to: {summary_path}")
        return 0
    finally:
        os.chdir(old_cwd)


if __name__ == "__main__":
    sys.exit(main())
