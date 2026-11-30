import os
import sys
from pathlib import Path

ENV_BIN = Path(sys.prefix) / "Library" / "bin"
if os.name == "nt" and ENV_BIN.exists():
    os.environ["PATH"] = f"{ENV_BIN};{os.environ.get('PATH', '')}"
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(ENV_BIN))

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch


def draw_box(ax, x, y, w, h, title, body, fc="#eef4fb", ec="#1f4e78"):
    box = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.02,rounding_size=0.02",
        facecolor=fc,
        edgecolor=ec,
        linewidth=1.8,
    )
    ax.add_patch(box)
    ax.text(
        x + w / 2,
        y + h * 0.72,
        title,
        ha="center",
        va="center",
        fontsize=10.5,
        fontweight="bold",
        color="#111111",
    )
    ax.text(
        x + w / 2,
        y + h * 0.33,
        body,
        ha="center",
        va="center",
        fontsize=8.8,
        color="#222222",
    )


def main():
    out_path = Path("docs/figures/pipeline_workflow.png")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(14.5, 6.2), dpi=300)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5,
        0.95,
        "PySEBAL ET, NDVI, kc & Biomass Pipeline Workflow",
        ha="center",
        va="center",
        fontsize=14,
        fontweight="bold",
    )
    ax.text(
        0.5,
        0.895,
        "Study Area: Miandoab Irrigation Scheme, Lake Urmia Basin | Grid: WGS 84 / UTM Zone 38N (30 m)",
        ha="center",
        va="center",
        fontsize=10,
        color="#333333",
    )

    draw_box(
        ax,
        0.04,
        0.54,
        0.25,
        0.26,
        "1. Input Datasets",
        "Landsat 8 L1TP (168034)\nSRTM DEM (30 m)\nGLDAS Noah Meteo\nSoilGrids / Hydraulic Layers",
        fc="#f3f7fc",
        ec="#2b5c8f",
    )
    draw_box(
        ax,
        0.375,
        0.54,
        0.25,
        0.26,
        "2. Check & Align (01 & 02)",
        "Band/QA & NDVI check\nWarp & resample to 30 m\nVerify CRS, grid & extent",
        fc="#edf7f2",
        ec="#236b4e",
    )
    draw_box(
        ax,
        0.71,
        0.54,
        0.25,
        0.26,
        "3. PySEBAL Run (03)",
        "Build pysebal_run.xlsx\nRun scene-aware PySEBAL\nETact_24, NDVI, kc, Biomass",
        fc="#fff8eb",
        ec="#9a6700",
    )
    draw_box(
        ax,
        0.20,
        0.14,
        0.27,
        0.25,
        "4. Post-Processing (04)",
        "Strict spatial match check\nPre/post NoData & gap mask\nAvailable-scene composites",
        fc="#f4effa",
        ec="#5b3a82",
    )
    draw_box(
        ax,
        0.54,
        0.14,
        0.28,
        0.25,
        "5. Maps & Summary (05)",
        "300 DPI comparison PNGs\nGrid, scale bar & North arrow\npostprocessing_summary.csv",
        fc="#eef4fb",
        ec="#1f4e78",
    )

    arrows = [
        ((0.29, 0.67), (0.375, 0.67)),
        ((0.625, 0.67), (0.71, 0.67)),
        ((0.835, 0.54), (0.335, 0.39)),
        ((0.47, 0.265), (0.54, 0.265)),
    ]
    for start, end in arrows:
        ax.add_patch(
            FancyArrowPatch(
                start,
                end,
                arrowstyle="-|>,head_length=8,head_width=4.5",
                color="#333333",
                linewidth=1.6,
                connectionstyle="arc3,rad=0.0",
            )
        )

    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved workflow diagram: {out_path}")


if __name__ == "__main__":
    main()