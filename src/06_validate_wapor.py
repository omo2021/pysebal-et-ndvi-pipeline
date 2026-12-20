"""Cross-comparison of PySEBAL ETact_24 against WaPOR v3 AETI.

PySEBAL (30 m) is averaged onto the coarser WaPOR grid, then pixel-wise
statistics, a scatter plot and a difference map are produced per scene.

Usage:  python src/06_validate_wapor.py --config config/config.yaml
"""
from __future__ import annotations

# --- Windows DLL guard: keep QGIS/OSGeo4W libraries out of this process. ---
# Must run BEFORE importing rasterio (old QGIS GDAL/GEOS DLLs on PATH can
# cause "DLL load failed" errors).
import os

os.environ["PATH"] = os.pathsep.join(
    p for p in os.environ.get("PATH", "").split(os.pathsep)
    if "QGIS" not in p.upper() and "OSGEO" not in p.upper()
)
# ----------------------------------------------------------------------------

import argparse
import calendar
import csv
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]

# Physically plausible daily ET range (mm/day); values outside are treated
# as invalid (guards against unflagged fill values such as -9999).
ET_MIN, ET_MAX = -5.0, 30.0


def days_for_unit(unit: str, d: date) -> int:
    """Divisor that converts the WaPOR value to mm/day."""
    if unit == "mm/day":
        return 1
    if unit == "mm/month":
        return calendar.monthrange(d.year, d.month)[1]
    if unit == "mm/dekad":
        if d.day <= 20:
            return 10
        return calendar.monthrange(d.year, d.month)[1] - 20
    raise ValueError(f"Unknown wapor_unit: {unit}")


def read_wapor_window(path: str, bounds, bounds_crs, pad_px: int = 2):
    """Read only the WaPOR window covering `bounds` (safe for large rasters)."""
    with rasterio.open(path) as src:
        l, b, r, t = transform_bounds(bounds_crs, src.crs, *bounds)
        inv = ~src.transform
        c0, r0 = inv * (l, t)
        c1, r1 = inv * (r, b)
        col0 = max(int(np.floor(min(c0, c1))) - pad_px, 0)
        col1 = min(int(np.ceil(max(c0, c1))) + pad_px, src.width)
        row0 = max(int(np.floor(min(r0, r1))) - pad_px, 0)
        row1 = min(int(np.ceil(max(r0, r1))) + pad_px, src.height)
        if col1 <= col0 or row1 <= row0:
            raise ValueError("PySEBAL extent does not overlap the WaPOR raster.")
        win = Window(col0, row0, col1 - col0, row1 - row0)
        data = src.read(1, window=win, masked=True).astype("float64")
        scale = src.scales[0] if src.scales else 1.0
        offset = src.offsets[0] if src.offsets else 0.0
        data = data * scale + offset
        return data, src.window_transform(win), src.crs


def _avg_to_grid(arr, src_transform, src_crs, shape, dst_transform, dst_crs):
    dst = np.zeros(shape, dtype="float32")
    reproject(
        arr.astype("float32"), dst,
        src_transform=src_transform, src_crs=src_crs,
        dst_transform=dst_transform, dst_crs=dst_crs,
        resampling=Resampling.average,
    )
    return dst


def aggregate_to_grid(path, shape, dst_transform, dst_crs, check_range=True):
    """Average a fine raster onto the target grid; also return valid fraction."""
    with rasterio.open(path) as src:
        a = src.read(1, masked=True).astype("float32")
        filled = a.filled(np.nan)
        valid = ~np.ma.getmaskarray(a) & np.isfinite(filled)
        if check_range:
            with np.errstate(invalid="ignore"):
                valid &= (filled >= ET_MIN) & (filled <= ET_MAX)
        valid = valid.astype("float32")
        vals = np.where(valid > 0, filled, 0).astype("float32")
        s_tr, s_crs = src.transform, src.crs
    mean_valid_vals = _avg_to_grid(vals, s_tr, s_crs, shape, dst_transform, dst_crs)
    frac = _avg_to_grid(valid, s_tr, s_crs, shape, dst_transform, dst_crs)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(frac > 0, mean_valid_vals / frac, np.nan)
    return mean, frac


def compute_metrics(ref: np.ndarray, est: np.ndarray) -> dict:
    """ref = WaPOR, est = PySEBAL."""
    diff = est - ref
    r = np.corrcoef(ref, est)[0, 1]
    slope, intercept = np.polyfit(ref, est, 1)
    return {
        "n_pixels": int(ref.size),
        "wapor_mean": float(ref.mean()),
        "pysebal_mean": float(est.mean()),
        "bias": float(diff.mean()),
        "pbias_pct": float(100 * diff.sum() / ref.sum()),
        "mae": float(np.abs(diff).mean()),
        "rmse": float(np.sqrt((diff ** 2).mean())),
        "r": float(r),
        "r2": float(r ** 2),
        "slope": float(slope),
        "intercept": float(intercept),
    }


def make_figure(label, wapor, sebal, keep, m, out_png):
    diff = np.where(keep, sebal - wapor, np.nan)
    vmax = np.nanpercentile(np.concatenate([wapor[keep], sebal[keep]]), 99)
    dlim = np.nanpercentile(np.abs(diff[keep]), 98)

    fig, ax = plt.subplots(2, 2, figsize=(12, 10))
    for a, data, title in [
        (ax[0, 0], np.where(keep, wapor, np.nan), "WaPOR v3 AETI (mm/day)"),
        (ax[0, 1], np.where(keep, sebal, np.nan), "PySEBAL ETact_24, aggregated (mm/day)"),
    ]:
        im = a.imshow(data, cmap="YlGnBu", vmin=0, vmax=vmax)
        a.set_title(title)
        a.axis("off")
        fig.colorbar(im, ax=a, shrink=0.8)

    im = ax[1, 0].imshow(diff, cmap="RdBu_r", vmin=-dlim, vmax=dlim)
    ax[1, 0].set_title("Difference: PySEBAL - WaPOR (mm/day)")
    ax[1, 0].axis("off")
    fig.colorbar(im, ax=ax[1, 0], shrink=0.8)

    x, y = wapor[keep], sebal[keep]
    hb = ax[1, 1].hexbin(x, y, gridsize=60, mincnt=1, cmap="viridis", bins="log")
    lim = [0, max(x.max(), y.max())]
    ax[1, 1].plot(lim, lim, "k--", lw=1, label="1:1")
    ax[1, 1].set_xlim(lim)
    ax[1, 1].set_ylim(lim)
    ax[1, 1].set_xlabel("WaPOR (mm/day)")
    ax[1, 1].set_ylabel("PySEBAL (mm/day)")
    ax[1, 1].text(
        0.03, 0.97,
        f"n={m['n_pixels']}\nR²={m['r2']:.2f}\nRMSE={m['rmse']:.2f}\n"
        f"Bias={m['bias']:.2f}\nMAE={m['mae']:.2f}",
        transform=ax[1, 1].transAxes, va="top",
        bbox=dict(fc="white", alpha=0.8),
    )
    ax[1, 1].legend(loc="lower right")
    fig.colorbar(hb, ax=ax[1, 1], shrink=0.8, label="log10(count)")
    fig.suptitle(f"PySEBAL vs WaPOR v3 - {label}", fontsize=14)
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=300)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "config.yaml"))
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)["validation"]["wapor"]

    rows = []
    for sc in cfg["scenes"]:
        d = date.fromisoformat(sc["date"])
        sebal_path = ROOT / sc["sebal_et"]
        is_url = str(sc["wapor"]).startswith("http")
        wapor_path = sc["wapor"] if is_url else str(ROOT / sc["wapor"])

        if not sebal_path.exists():
            sys.exit(f"[{sc['label']}] PySEBAL file not found: {sebal_path}")
        if not is_url and not Path(wapor_path).exists():
            sys.exit(f"[{sc['label']}] WaPOR file not found: {wapor_path}\n"
                     "Download it and/or fix the 'wapor:' path in config.yaml.")

        with rasterio.open(sebal_path) as s:
            bounds, bcrs = s.bounds, s.crs

        wapor, w_tr, w_crs = read_wapor_window(wapor_path, bounds, bcrs)
        wapor = wapor / days_for_unit(sc["wapor_unit"], d)

        sebal, frac = aggregate_to_grid(sebal_path, wapor.shape, w_tr, w_crs)

        keep = (
            ~np.ma.getmaskarray(wapor)
            & np.isfinite(wapor.filled(np.nan))
            & np.isfinite(sebal)
            & (frac >= cfg["min_valid_fraction"])
            & (wapor.filled(-1) >= 0)
        )
        if cfg.get("cropland_mask"):
            mfrac = aggregate_to_grid(ROOT / cfg["cropland_mask"], wapor.shape,
                                      w_tr, w_crs, check_range=False)[0]
            keep &= np.nan_to_num(mfrac) >= cfg["cropland_min_fraction"]

        wapor_arr = wapor.filled(np.nan)
        if keep.sum() < 10:
            print(f"[{sc['label']}] too few valid pixels ({keep.sum()}); skipped.")
            continue

        print(f"[{sc['label']}] WaPOR range after unit conversion: "
              f"{np.nanmin(wapor_arr[keep]):.2f}-{np.nanmax(wapor_arr[keep]):.2f} mm/day")

        m = compute_metrics(wapor_arr[keep], sebal[keep])
        m.update(label=sc["label"], masked_to_cropland=bool(cfg.get("cropland_mask")))
        rows.append(m)
        make_figure(sc["label"], wapor_arr, sebal, keep, m,
                    ROOT / "docs" / "figures" / f"validation_wapor_{sc['label']}.png")
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()})

    out_csv = ROOT / "data" / "outputs" / "validation" / "wapor_metrics.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"Saved {out_csv}")


if __name__ == "__main__":
    main()