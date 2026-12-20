"""Generate docs/figures/pipeline_workflow.png.

Draws the six pipeline stages as a snake-layout flow chart (left-to-right on
the first row, right-to-left on the second) with straight, orthogonal arrows.

Usage:  python scripts/make_workflow_diagram.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures" / "pipeline_workflow.png"

# Canvas and box geometry (1 data unit = 1 inch)
FIG_W, FIG_H = 13.0, 8.8
BOX_W, BOX_H = 3.5, 2.8
COL_X = [0.45, 4.85, 9.25]
ROW_Y = [4.5, 1.0]  # row 0 (top), row 1 (bottom)

INK = "#1F2933"
BODY = "#2B2F36"
ARROW = "#4A4F57"

STEPS = [
    dict(num="1", title="Input datasets", col=0, row=0,
         edge="#2F5D8C", face="#F3F6FB",
         lines=["Landsat 8 L1TP (path/row 168034)",
                "SRTM DEM (30 m)",
                "GLDAS Noah meteorology",
                "SoilGrids / hydraulic layers"]),
    dict(num="2", title="Check & align (01, 02)", col=1, row=0,
         edge="#2E7D5B", face="#EEF7F2",
         lines=["Band/QA check and NDVI",
                "Warp & resample to 30 m grid",
                "Verify CRS, grid and extent"]),
    dict(num="3", title="PySEBAL run (03)", col=2, row=0,
         edge="#B07A12", face="#FFF8EA",
         lines=["Build pysebal_run.xlsx from config",
                "Run scene-aware PySEBAL",
                "ETact_24, NDVI, kc, Biomass"]),
    dict(num="4", title="Post-processing (04)", col=2, row=1,
         edge="#6B4C9A", face="#F5F0FA",
         lines=["Strict spatial-match check",
                "Pre/post NoData and gap-fill",
                "Available-scene composites",
                "postprocessing_summary.csv"]),
    dict(num="5", title="Maps & summary (05)", col=1, row=1,
         edge="#2A6496", face="#EDF4FB",
         lines=["300 DPI comparison figures",
                "Grid, scale bar, North arrow",
                "ET, NDVI, kc and biomass maps"]),
    dict(num="6", title="WaPOR comparison (6,7)", col=0, row=1,
         edge="#1B8A8F", face="#ECF8F8",
         lines=["WaPOR v3 AETI + WorldCover masks",
                "Aggregate raw ETact_24 to ~250 m",
                "Bias, RMSE, r, R\u00b2 by land cover",
                "ETa = kc x ETref diagnostics (07)"]),
]


def box_origin(step):
    return COL_X[step["col"]], ROW_Y[step["row"]]


def draw_box(ax, step):
    x, y = box_origin(step)
    top = y + BOX_H
    ax.add_patch(FancyBboxPatch(
        (x, y), BOX_W, BOX_H,
        boxstyle="round,pad=0,rounding_size=0.18",
        fc=step["face"], ec=step["edge"], lw=2.2))
    ax.add_patch(Circle((x + 0.5, top - 0.52), 0.26, fc=step["edge"], ec="none"))
    ax.text(x + 0.5, top - 0.52, step["num"], color="white", ha="center",
            va="center", fontsize=12, fontweight="bold")
    ax.text(x + 0.95, top - 0.52, step["title"], ha="left", va="center",
            fontsize=12.5, fontweight="bold", color=INK)
    ax.plot([x + 0.3, x + BOX_W - 0.3], [top - 0.98] * 2,
            color=step["edge"], lw=1.0, alpha=0.5)
    for i, line in enumerate(step["lines"]):
        ax.text(x + 0.32, top - 1.38 - i * 0.4, "\u2022  " + line,
                ha="left", va="center", fontsize=10, color=BODY)


def draw_arrow(ax, p0, p1):
    ax.add_patch(FancyArrowPatch(
        p0, p1, arrowstyle="-|>", mutation_scale=20, lw=2.2,
        color=ARROW, shrinkA=0, shrinkB=0))


def main():
    fig = plt.figure(figsize=(FIG_W, FIG_H), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, FIG_W)
    ax.set_ylim(0, FIG_H)
    ax.axis("off")

    ax.text(FIG_W / 2, 8.4, "PySEBAL ET, NDVI, kc & Biomass Pipeline",
            ha="center", va="center", fontsize=18, fontweight="bold", color=INK)
    ax.text(FIG_W / 2, 7.95,
            "Miandoab Irrigation Scheme, Lake Urmia Basin   |   "
            "WGS 84 / UTM zone 38N, 30 m",
            ha="center", va="center", fontsize=11, color="#59616b")

    for step in STEPS:
        draw_box(ax, step)

    y_mid_top = ROW_Y[0] + BOX_H / 2
    y_mid_bot = ROW_Y[1] + BOX_H / 2
    gap = 0.08
    # Row 1: left -> right
    draw_arrow(ax, (COL_X[0] + BOX_W + gap, y_mid_top), (COL_X[1] - gap, y_mid_top))
    draw_arrow(ax, (COL_X[1] + BOX_W + gap, y_mid_top), (COL_X[2] - gap, y_mid_top))
    # Down from step 3 to step 4
    x_down = COL_X[2] + BOX_W / 2
    draw_arrow(ax, (x_down, ROW_Y[0] - gap), (x_down, ROW_Y[1] + BOX_H + gap))
    # Row 2: right -> left
    draw_arrow(ax, (COL_X[2] - gap, y_mid_bot), (COL_X[1] + BOX_W + gap, y_mid_bot))
    draw_arrow(ax, (COL_X[1] - gap, y_mid_bot), (COL_X[0] + BOX_W + gap, y_mid_bot))

    ax.text(FIG_W / 2, 0.45,
            "Parameters are set in config/config.yaml.  "
            "WaPOR rasters are downloaded to data/external/ (ignored by Git).",
            ha="center", va="center", fontsize=9.5, color="#59616b", style="italic")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white")
    plt.close(fig)
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()