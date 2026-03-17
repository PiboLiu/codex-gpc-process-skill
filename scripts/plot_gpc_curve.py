#!/usr/bin/env python3
"""Plot normalized GPC chromatograms from .arw files."""

from __future__ import annotations

import argparse
import os
import shutil
import sys

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np


def copy_raw_to_csv(path_raw: str) -> str:
    """Copy the .arw file to *_orig.csv if missing and return that path."""
    if not os.path.isfile(path_raw):
        raise FileNotFoundError(path_raw)

    folder, fname = os.path.split(path_raw)
    stem, ext = os.path.splitext(fname)
    if ext.lower() != ".arw":
        raise ValueError("Input file must be .arw")

    path_csv_src = os.path.join(folder, stem + "_orig.csv")
    if not os.path.exists(path_csv_src):
        shutil.copy2(path_raw, path_csv_src)

    return path_csv_src


def _detect_and_read_text(path: str, encodings: tuple[str, ...] = ("utf-8", "gbk", "latin1")) -> str:
    """Read a text file with fallback encodings."""
    last_err = None
    for enc in encodings:
        try:
            with open(path, "r", encoding=enc) as handle:
                return handle.read()
        except Exception as exc:  # pylint: disable=broad-except
            last_err = exc
    if last_err is None:
        raise RuntimeError("Failed to read file.")
    raise last_err


def read_two_column_text(path: str) -> tuple[np.ndarray, np.ndarray]:
    """Read two numeric columns (retention time, intensity), skipping metadata lines."""
    text = _detect_and_read_text(path)
    times: list[float] = []
    intensities: list[float] = []

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue

        line = line.replace(",", " ")
        parts = line.split()
        if len(parts) < 2:
            continue

        try:
            t_val = float(parts[0])
            i_val = float(parts[1])
        except ValueError:
            continue

        times.append(t_val)
        intensities.append(i_val)

    if not times:
        raise ValueError("No valid (T, I) numeric data.")

    t_arr = np.array(times, dtype=float)
    i_arr = np.array(intensities, dtype=float)
    idx = np.argsort(t_arr)
    return t_arr[idx], i_arr[idx]


def normalize_in_window(
    times: np.ndarray,
    intensities: np.ndarray,
    x_min: float,
    x_max: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Crop to the requested x-window and normalize by the local absolute peak."""
    mask = (times >= x_min) & (times <= x_max)
    if not np.any(mask):
        raise ValueError(f"No data points inside [{x_min}, {x_max}].")

    t_sel = times[mask]
    i_sel = intensities[mask]
    peak = float(np.max(np.abs(i_sel)))
    if peak == 0:
        raise ValueError("Peak height is zero in the selected window.")

    return t_sel, i_sel / peak


def save_normalized_csv(times: np.ndarray, intensities: np.ndarray, out_csv: str) -> None:
    """Save normalized curve data."""
    data = np.column_stack([times, intensities])
    header = "Retention time (min),Normalized intensity"
    np.savetxt(out_csv, data, delimiter=",", header=header, comments="")


def process_one_file(path_raw: str, x_min: float, x_max: float, invert_signal: bool = False) -> dict:
    """Read, crop, normalize, and save normalized CSV for one raw file."""
    folder, fname = os.path.split(path_raw)
    stem, _ = os.path.splitext(fname)
    path_csv_src = copy_raw_to_csv(path_raw)
    print(f"[INFO] Source csv created: {path_csv_src}")

    times, intensities = read_two_column_text(path_csv_src)
    if invert_signal:
        intensities = -intensities
        print(f"[INFO] Signal inverted for {fname}.")

    print(f"[INFO] Loaded {len(times)} data points from {fname}.")
    t_sel, i_norm = normalize_in_window(times, intensities, x_min, x_max)

    out_csv = os.path.join(folder, stem + "_norm.csv")
    save_normalized_csv(t_sel, i_norm, out_csv)
    print(f"[INFO] Normalized csv saved to: {out_csv}")

    return {
        "label": stem,
        "T": t_sel,
        "I_norm": i_norm,
        "csv": out_csv,
    }


def get_palette(n_lines: int) -> list[tuple[float, float, float, float] | tuple[float, float, float]]:
    """Return a stable palette for overlay plots."""
    palette_rgb255 = [
        (118, 80, 6),
        (6, 78, 84),
        (241, 118, 113),
        (3, 157, 178),
        (112, 25, 102),
        (218, 33, 26),
        (182, 180, 32),
        (248, 108, 31),
        (15, 44, 130),
        (92, 174, 219),
        (138, 103, 39),
    ]
    palette = [(r / 255.0, g / 255.0, b / 255.0) for r, g, b in palette_rgb255]
    if n_lines <= len(palette):
        return palette[:n_lines]

    extra_needed = n_lines - len(palette)
    return palette + [plt.cm.tab20(i % 20) for i in range(extra_needed)]


def plot_overlay(
    datasets: list[dict],
    x_min: float,
    x_max: float,
    out_tif: str,
    dpi: int = 600,
    y_min: float | None = None,
    y_max: float | None = None,
    y_auto: bool = False,
) -> None:
    """Plot one or more normalized curves."""
    fig, ax = plt.subplots(figsize=(8.2, 4.5))
    colors = get_palette(len(datasets))

    for data, color in zip(datasets, colors):
        ax.plot(data["T"], data["I_norm"], linewidth=1.0, label=data["label"], color=color)

    ax.set_xlim(x_min, x_max)
    if y_min is not None or y_max is not None:
        y0, y1 = ax.get_ylim()
        ax.set_ylim(
            y_min if y_min is not None else y0,
            y_max if y_max is not None else y1,
        )
    elif y_auto:
        all_vals = np.concatenate([d["I_norm"] for d in datasets])
        ymin_data = float(np.min(all_vals))
        ymax_data = float(np.max(all_vals))
        if ymin_data == ymax_data:
            pad = 0.05 if ymax_data == 0 else 0.05 * abs(ymax_data)
            ax.set_ylim(ymin_data - pad, ymax_data + pad)
        else:
            pad = 0.05 * (ymax_data - ymin_data)
            ax.set_ylim(ymin_data - pad, ymax_data + pad)
    else:
        ax.set_ylim(-0.05, 1.05)

    ax.set_xlabel("Retention time /min")
    ax.set_ylabel("Normalized intensity")
    ax.legend(loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False)
    fig.subplots_adjust(left=0.12, right=0.7, bottom=0.14, top=0.95)
    fig.savefig(out_tif, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Overlay normalized GPC chromatograms in a fixed x-range.")
    parser.add_argument("--x-min", type=float, required=True, help="Required x-min (minutes).")
    parser.add_argument("--x-max", type=float, required=True, help="Required x-max (minutes).")
    parser.add_argument("raw_paths", nargs="+", help="One or more .arw files to plot.")
    parser.add_argument(
        "--invert-signal",
        action="store_true",
        help="Multiply the intensity column by -1 before processing.",
    )
    parser.add_argument(
        "--invert-files",
        action="append",
        default=[],
        help="Only invert specific files by path or basename. Repeat this option if needed.",
    )
    parser.add_argument("--dpi", type=int, default=600, help="Export resolution for the tif output.")
    parser.add_argument("--y-min", type=float, default=None, help="Optional y-min.")
    parser.add_argument("--y-max", type=float, default=None, help="Optional y-max.")
    parser.add_argument("--y-auto", action="store_true", help="Autoscale y instead of using the fixed range.")
    parser.add_argument("--out", default=None, help="Output path for the combined tif.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    if args.x_min >= args.x_max:
        print("[ERROR] x-min must be less than x-max.", file=sys.stderr)
        return 1

    if args.out is None:
        stems = [os.path.splitext(os.path.basename(path))[0] for path in args.raw_paths]
        first_dir = os.path.dirname(os.path.abspath(args.raw_paths[0]))
        out_path = os.path.join(first_dir, stems[0] + ".tif") if len(stems) == 1 else os.path.join(first_dir, "A".join(stems) + ".tif")
    else:
        out_path = args.out

    invert_set_full = {os.path.abspath(os.path.normpath(path)) for path in args.invert_files}
    invert_set_base = {os.path.basename(path) for path in args.invert_files}

    datasets: list[dict] = []
    for raw_path in args.raw_paths:
        try:
            raw_full = os.path.abspath(os.path.normpath(raw_path))
            invert_this = (
                args.invert_signal
                or raw_full in invert_set_full
                or os.path.basename(raw_full) in invert_set_base
            )
            datasets.append(
                process_one_file(
                    raw_path,
                    x_min=args.x_min,
                    x_max=args.x_max,
                    invert_signal=invert_this,
                )
            )
        except Exception as exc:  # pylint: disable=broad-except
            print(f"[ERROR] {raw_path}: {exc}", file=sys.stderr)
            return 1

    try:
        plot_overlay(
            datasets,
            args.x_min,
            args.x_max,
            out_path,
            dpi=args.dpi,
            y_min=args.y_min,
            y_max=args.y_max,
            y_auto=args.y_auto,
        )
        print(f"[INFO] Combined plot saved to: {out_path}")
    except Exception as exc:  # pylint: disable=broad-except
        print(f"[ERROR] Plotting failed: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
