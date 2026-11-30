import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ENV_BIN = Path(sys.prefix) / "Library" / "bin"
if os.name == "nt" and ENV_BIN.exists():
    os.environ["PATH"] = f"{ENV_BIN};{os.environ.get('PATH', '')}"
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(ENV_BIN))

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
import numpy as np
import yaml
from osgeo import gdal

gdal.UseExceptions()
DATE_PATTERN = re.compile(r"(\d{4})[_-](\d{2})[_-](\d{2})")


def load_config(p: Path) -> dict:
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {} if p.exists() else {}


def read_raster(path: Path):
    ds = gdal.Open(str(path), gdal.GA_ReadOnly)
    if ds is None:
        raise RuntimeError(f"Failed to open raster: {path}")
    b = ds.GetRasterBand(1)
    nd = b.GetNoDataValue()
    arr = b.ReadAsArray().astype(np.float32)
    bad = ~np.isfinite(arr) | (np.isclose(arr, float(nd)) if nd is not None else False)
    arr[bad] = np.nan
    gt = ds.GetGeoTransform()
    extent = [
        gt[0],
        gt[0] + ds.RasterXSize * gt[1] + ds.RasterYSize * gt[2],
        gt[3] + ds.RasterXSize * gt[4] + ds.RasterYSize * gt[5],
        gt[3],
    ]
    ds = None
    return arr, extent, gt


def add_scale_bar(ax, extent, length_m: float = 5000.0):
    xmin, xmax, ymin, ymax = extent
    w = xmax - xmin
    h = ymax - ymin
    if w <= 0 or h <= 0 or w > 1e8:
        return
    bar_w = min(length_m, w * 0.22)
    x0 = xmin + w * 0.06
    y0 = ymin + h * 0.06
    ax.add_patch(Rectangle((x0, y0), bar_w, h * 0.015, facecolor="black", edgecolor="white", linewidth=0.8, zorder=6))
    ax.add_patch(Rectangle((x0 + bar_w * 0.5, y0), bar_w * 0.5, h * 0.015, facecolor="white", edgecolor="black", linewidth=0.8, zorder=6))
    label = f"{bar_w / 1000:.0f} km" if bar_w >= 1000 else f"{bar_w:.0f} m"
    ax.text(
        x0 + bar_w * 0.5,
        y0 + h * 0.022,
        label,
        ha="center",
        va="bottom",
        fontsize=9,
        fontweight="bold",
        color="black",
        bbox=dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.8, edgecolor="none"),
        zorder=7,
    )


def add_north_arrow(ax, extent):
    xmin, xmax, ymin, ymax = extent
    w = xmax - xmin
    h = ymax - ymin
    x = xmax - w * 0.07
    y_base = ymax - h * 0.16
    y_tip = ymax - h * 0.06
    arrow = FancyArrowPatch(
        (x, y_base),
        (x, y_tip),
        arrowstyle="-|>,head_length=7,head_width=4",
        color="black",
        linewidth=1.5,
        zorder=7,
    )
    ax.add_patch(arrow)
    ax.text(
        x,
        y_tip + h * 0.012,
        "N",
        ha="center",
        va="bottom",
        fontsize=10,
        fontweight="bold",
        color="black",
        bbox=dict(boxstyle="round,pad=0.12", facecolor="white", alpha=0.8, edgecolor="none"),
        zorder=8,
    )


def discover_scenes(root: Path, kw: str) -> list[tuple[datetime, Path]]:
    items = []
    if not root.exists():
        return items
    for p in sorted(root.rglob("*.tif")):
        if "postprocessed" in p.parts:
            continue
        if kw.lower() in p.name.lower():
            m = DATE_PATTERN.search(p.stem)
            if m:
                items.append((datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))), p))
    return sorted(items, key=lambda x: x[0])


def plot_pair(
    var: str,
    title_label: str,
    unit: str,
    cmap: str,
    vmin: float,
    vmax: float,
    d1: datetime,
    p1: Path,
    d2: datetime,
    p2: Path,
    out_png: Path,
    study_area: str,
    interp_note: str,
    dpi: int = 300,
):
    a1, ext1, _ = read_raster(p1)
    a2, ext2, _ = read_raster(p2)
    extent = [
        min(ext1[0], ext2[0]),
        max(ext1[1], ext2[1]),
        min(ext1[2], ext2[2]),
        max(ext1[3], ext2[3]),
    ]

    plt.rcParams.update({
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.labelsize": 11,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
    })

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 6.8), dpi=dpi, constrained_layout=True)
    panels = [
        (axes[0], a1, f"{d1.strftime('%Y-%m-%d')} (Available scene)"),
        (axes[1], a2, f"{d2.strftime('%Y-%m-%d')} (Available scene)"),
    ]

    im = None
    for ax, arr, panel_title in panels:
        im = ax.imshow(arr, cmap=cmap, vmin=vmin, vmax=vmax, extent=extent, origin="upper")
        # Study domain / raster extent boundary
        ax.add_patch(
            Rectangle(
                (extent[0], extent[2]),
                extent[1] - extent[0],
                extent[3] - extent[2],
                fill=False,
                edgecolor="#222222",
                linewidth=1.5,
                linestyle="-",
                zorder=5,
            )
        )
        ax.set_title(panel_title)
        ax.set_xlabel("Easting / X")
        ax.set_ylabel("Northing / Y")
        ax.grid(True, linestyle="--", linewidth=0.6, alpha=0.45, color="#333333")
        ax.ticklabel_format(style="plain", useOffset=False)
        add_scale_bar(ax, extent)
        add_north_arrow(ax, extent)

    cbar = fig.colorbar(im, ax=axes, shrink=0.88, pad=0.02)
    cbar.set_label(f"{title_label} ({unit})", fontsize=11, fontweight="bold")

    fig.suptitle(
        f"{title_label} Comparison — {study_area}\n"
        f"Scenes: {d1.strftime('%Y-%m-%d')} vs. {d2.strftime('%Y-%m-%d')} | Sources: Landsat 8, SRTM, GLDAS, SoilGrids",
        fontsize=14,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.005,
        f"Interpretation: {interp_note}",
        fontsize=10.5,
        style="italic",
    )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved high-res figure ({dpi} DPI): {out_png}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/config.yaml")
    cfg = load_config(Path(ap.parse_args().config))
    out_base = Path(cfg.get("paths", {}).get("outputs", "data/outputs"))
    fig_dir = Path(cfg.get("paths", {}).get("figures", "docs/figures"))
    study_area = cfg.get("study_area", "Miandoab Irrigation Scheme, Lake Urmia Basin")
    dpi = int(cfg.get("plotting", {}).get("dpi", 300))

    specs = [
        (
            "ETact_24",
            "ETact_24",
            "Actual Evapotranspiration (ETact_24)",
            "mm/day",
            "YlGnBu",
            0.0,
            10.0,
            "etact_24_may_vs_jul_2019.png",
            "Higher ET in late May reflects active spring/early-summer crop growth and soil moisture availability; July shifts toward localized irrigated strips while drier/unirrigated zones drop.",
        ),
        (
            "NDVI",
            "NDVI",
            "Normalized Difference Vegetation Index (NDVI)",
            "index",
            "RdYlGn",
            -0.65,
            0.85,
            "ndvi_may_vs_jul_2019.png",
            "Negative values (down to ~ -0.64) capture water/non-vegetated surfaces; greener irrigated areas in May shift toward harvested or water-stressed patches by late July.",
        ),
        (
            "kc",
            "kc_30m",
            "Crop Coefficient (kc)",
            "dimensionless",
            "PuBuGn",
            0.0,
            1.8,
            "kc_may_vs_jul_2019.png",
            "kc tracks canopy development and irrigation demand across the command area, peaking where dense irrigated vegetation coincides with high evaporative demand.",
        ),
        (
            "Biomass_production",
            "Biomass_production_30m",
            "Daily Biomass Production",
            "kg/ha/day",
            "YlGn",
            0.0,
            220.0,
            "biomass_production_may_vs_jul_2019.png",
            "Biomass production mirrors photosynthetic activity (NDVI) and available water; inspect non-crop/NoData masks where values approach zero or slightly negative bounds.",
        ),
    ]

    for var, kw, label, unit, cmap, vmin, vmax, fname, note in specs:
        scenes = discover_scenes(out_base, kw)
        if len(scenes) >= 2:
            plot_pair(
                var,
                label,
                unit,
                cmap,
                vmin,
                vmax,
                scenes[0][0],
                scenes[0][1],
                scenes[-1][0],
                scenes[-1][1],
                fig_dir / fname,
                study_area,
                note,
                dpi=dpi,
            )
        else:
            print(f"[{var}] Need at least 2 scenes to plot comparison (found {len(scenes)}).")


if __name__ == "__main__":
    main()