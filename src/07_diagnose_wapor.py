"""Diagnose why PySEBAL ETact_24 differs from WaPOR AETI.

Both products can be written as  ETa = kc x ETref  (kc = ETa / ETref).  For every
WaPOR cell the log-ratio of the two ETa estimates splits exactly into

    ln(ETa_P / ETa_W) = ln(kc_P / kc_W) + ln(ETref_P / ETref_W)
          total gap   =  surface (kc) part  +  reference-ET (weather) part

P = PySEBAL (raw ETact_24, ETref_24 on the WaPOR grid), W = WaPOR v3 (AETI and
reference ET, RET).  The geometric-mean ratios are reported for the cell
selections "all" and "cropland", plus a breakdown by WaPOR ETa quartile.

Needs the outputs of scripts/download_wapor.py (AETI and RET) and, for the
cropland selection, scripts/download_worldcover.py.

Usage:  python src/07_diagnose_wapor.py --config config/config.yaml
"""
from __future__ import annotations

# --- Windows DLL guard (keep QGIS/OSGeo4W libraries out of this process) ---
import os

os.environ["PATH"] = os.pathsep.join(
    p for p in os.environ.get("PATH", "").split(os.pathsep)
    if "QGIS" not in p.upper() and "OSGEO" not in p.upper()
)
# ---------------------------------------------------------------------------

import argparse
import csv
import importlib.util
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml
from rasterio.warp import Resampling, reproject

# Re-use the helpers of the comparison step (module name starts with a digit,
# so it cannot be imported with a normal import statement).
_spec = importlib.util.spec_from_file_location(
    "validate_wapor", Path(__file__).with_name("06_validate_wapor.py"))
vw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vw)
ROOT = vw.ROOT

FLOOR = 0.1  # mm/day; cells below this are excluded from ratios and logs


def resample_to(arr, src_tr, src_crs, shape, dst_tr, dst_crs):
    """Bilinear resampling of a (coarse) raster onto the AETI grid."""
    dst = np.full(shape, np.nan, dtype="float32")
    reproject(arr.astype("float32"), dst, src_transform=src_tr, src_crs=src_crs,
              dst_transform=dst_tr, dst_crs=dst_crs, src_nodata=np.nan,
              dst_nodata=np.nan, resampling=Resampling.bilinear)
    return dst


def pct(mean_log_ratio: float) -> float:
    """Geometric-mean ratio expressed as a percentage difference."""
    return float(100.0 * (np.exp(mean_log_ratio) - 1.0))


def decompose(eta_w, eta_p, ref_w, ref_p) -> dict:
    ok = (eta_w > FLOOR) & (eta_p > FLOOR) & (ref_w > FLOOR) & (ref_p > FLOOR)
    lr_eta = np.log(eta_p[ok] / eta_w[ok])
    lr_ref = np.log(ref_p[ok] / ref_w[ok])
    lr_kc = lr_eta - lr_ref
    m_eta, m_ref, m_kc = lr_eta.mean(), lr_ref.mean(), lr_kc.mean()
    return {
        "n_decomp": int(ok.sum()),
        "eta_diff_pct": pct(m_eta),
        "ref_diff_pct": pct(m_ref),
        "kc_diff_pct": pct(m_kc),
        # share of the ETa gap that comes from the reference-ET part
        "share_from_ref_pct": float(100 * m_ref / m_eta) if abs(m_eta) > 0.02 else np.nan,
    }


def quartile_table(eta_w, eta_p, ref_w, ref_p):
    edges = np.quantile(eta_w, [0, .25, .5, .75, 1.0])
    idx = np.clip(np.digitize(eta_w, edges[1:-1]), 0, 3)
    rows = []
    for q in range(4):
        s = idx == q
        rows.append({
            "quartile": q + 1,
            "wapor_eta_range": f"{edges[q]:.2f}-{edges[q + 1]:.2f}",
            "n": int(s.sum()),
            "wapor_eta": float(eta_w[s].mean()),
            "pysebal_eta": float(eta_p[s].mean()),
            "bias": float((eta_p[s] - eta_w[s]).mean()),
            "wapor_ref": float(ref_w[s].mean()),
            "pysebal_ref": float(ref_p[s].mean()),
            "wapor_kc": float((eta_w[s] / ref_w[s]).mean()),
            "pysebal_kc": float((eta_p[s] / ref_p[s]).mean()),
        })
    return rows


def make_figure(label, arrays, results, quart, out_png):
    eta_w, eta_p, ref_w, ref_p = arrays
    kc_w, kc_p = eta_w / ref_w, eta_p / ref_p
    fig, ax = plt.subplots(2, 2, figsize=(12, 10))

    def hexpanel(a, x, y, xl, yl, title, upper=None):
        hb = a.hexbin(x, y, gridsize=55, mincnt=1, cmap="viridis", bins="log")
        top = upper or max(np.nanpercentile(x, 99.5), np.nanpercentile(y, 99.5))
        a.plot([0, top], [0, top], "k--", lw=1)
        a.set_xlim(0, top)
        a.set_ylim(0, top)
        a.set_xlabel(xl)
        a.set_ylabel(yl)
        a.set_title(title)
        fig.colorbar(hb, ax=a, shrink=0.8, label="log10(count)")

    hexpanel(ax[0, 0], ref_w, ref_p, "WaPOR reference ET (mm/day)",
             "PySEBAL ETref_24 (mm/day)", "Reference ET, cropland cells (WaPOR RET is coarse)")
    hexpanel(ax[0, 1], kc_w, kc_p, "WaPOR kc = AETI / RET",
             "PySEBAL kc = ETact_24 / ETref_24", "Crop coefficient, cropland cells")

    names = ["ETa", "Reference ET", "kc"]
    keys = ["eta_diff_pct", "ref_diff_pct", "kc_diff_pct"]
    width = 0.38
    for i, (variant, color) in enumerate([("all", "#9aa5b1"), ("cropland", "#1B8A8F")]):
        if variant not in results:
            continue
        vals = [results[variant][k] for k in keys]
        pos = np.arange(3) + (i - 0.5) * width
        bars = ax[1, 0].bar(pos, vals, width, label=variant, color=color)
        for b, v in zip(bars, vals):
            ax[1, 0].text(b.get_x() + b.get_width() / 2, v, f"{v:+.0f}%",
                          ha="center", va="bottom" if v >= 0 else "top", fontsize=9)
    ax[1, 0].axhline(0, color="k", lw=0.8)
    ax[1, 0].set_xticks(np.arange(3))
    ax[1, 0].set_xticklabels(names)
    ax[1, 0].set_ylabel("PySEBAL vs WaPOR (geometric mean, %)")
    ax[1, 0].set_title("Where does the gap come from?")
    ax[1, 0].legend()

    x = np.arange(4)
    ax[1, 1].bar(x - 0.2, [q["wapor_eta"] for q in quart], 0.4, label="WaPOR", color="#2F5D8C")
    ax[1, 1].bar(x + 0.2, [q["pysebal_eta"] for q in quart], 0.4, label="PySEBAL", color="#B07A12")
    ax[1, 1].set_xticks(x)
    ax[1, 1].set_xticklabels([f"Q{q['quartile']}\n{q['wapor_eta_range']}" for q in quart])
    ax[1, 1].set_xlabel("WaPOR ETa quartile (mm/day), cropland cells")
    ax[1, 1].set_ylabel("Mean ETa (mm/day)")
    ax[1, 1].set_title("Bias by ET level")
    ax[1, 1].legend()

    fig.suptitle(f"PySEBAL vs WaPOR v3: ETa = kc x ETref - {label}", fontsize=14)
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=300)
    plt.close(fig)


def need(path: Path, what: str):
    if not path.exists():
        msg = f"{what} not found: {path}"
        if path.parent.exists():
            files = sorted(p.name for p in path.parent.iterdir())[:40]
            msg += "\nFiles in that folder:\n  " + "\n  ".join(files)
        sys.exit(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config" / "config.yaml"))
    args = ap.parse_args()
    with open(args.config, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)["validation"]["wapor"]

    classes = {"cropland": cfg.get("cropland_class", 40),
               "water": cfg.get("water_class", 80)}
    max_water = float(cfg.get("max_water_fraction", 0.05))
    min_crop = float(cfg.get("min_cropland_fraction", 0.5))
    min_valid = float(cfg["min_valid_fraction"])
    lc_rel = cfg.get("landcover")
    lc_path = ROOT / lc_rel if lc_rel else None
    have_lc = lc_path is not None and lc_path.exists()
    if not have_lc:
        print("Land-cover raster missing: only the 'all' selection will be analysed.")

    cache, rows, bin_rows = {}, [], []
    for sc in cfg["scenes"]:
        d = date.fromisoformat(sc["date"])
        p_eta, p_ref = ROOT / sc["sebal_et"], ROOT / sc["sebal_etref"]
        w_eta, w_ret = ROOT / sc["wapor"], ROOT / sc["wapor_ret"]
        need(p_eta, "PySEBAL ETact_24")
        need(p_ref, "PySEBAL ETref_24 (config key sebal_etref)")
        need(w_eta, "WaPOR AETI")
        need(w_ret, "WaPOR RET (run: python scripts/download_wapor.py "
                    "--product L1-RET-D --key wapor_ret)")

        with rasterio.open(p_eta) as s:
            bounds, bcrs = s.bounds, s.crs
        eta_m, tr, crs = vw.read_wapor_window(str(w_eta), bounds, bcrs)
        ret_m, tr2, crs2 = vw.read_wapor_window(str(w_ret), bounds, bcrs)
        eta_w = eta_m.filled(np.nan) / vw.days_for_unit(sc["wapor_unit"], d)
        ret_native = ret_m.filled(np.nan) / vw.days_for_unit(
            sc.get("wapor_ret_unit", "mm/day"), d)
        if ret_m.shape == eta_m.shape and np.allclose(tuple(tr), tuple(tr2)):
            ret_w = ret_native
        else:
            print(f"\n[{sc['label']}] WaPOR RET grid: {ret_m.shape[1]} x {ret_m.shape[0]} px "
                  f"of {abs(tr2.a):.3f} deg (AETI: {abs(tr.a):.4f} deg); values "
                  f"{np.nanmin(ret_native):.2f} - {np.nanmax(ret_native):.2f} mm/day.\n"
                  "  RET is much coarser than AETI, so it is resampled bilinearly: "
                  "compare means, not cell-by-cell patterns.")
            ret_w = resample_to(ret_native, tr2, crs2, eta_w.shape, tr, crs)

        eta_p, f1 = vw.aggregate_to_grid(p_eta, eta_w.shape, tr, crs)
        ref_p, f2 = vw.aggregate_to_grid(p_ref, eta_w.shape, tr, crs)

        keep = (np.isfinite(eta_w) & np.isfinite(ret_w) & np.isfinite(eta_p)
                & np.isfinite(ref_p) & (f1 >= min_valid) & (f2 >= min_valid)
                & (eta_w >= 0) & (ret_w > 0))
        print(f"\n[{sc['label']}] ranges on valid cells (mm/day)")
        print(f"  WaPOR AETI      {np.nanmin(eta_w[keep]):.2f} - {np.nanmax(eta_w[keep]):.2f}")
        print(f"  WaPOR RET       {np.nanmin(ret_w[keep]):.2f} - {np.nanmax(ret_w[keep]):.2f}"
              "   (reference ET: expect roughly 4-10 in May-July)")
        print(f"  PySEBAL ETact   {np.nanmin(eta_p[keep]):.2f} - {np.nanmax(eta_p[keep]):.2f}")
        print(f"  PySEBAL ETref   {np.nanmin(ref_p[keep]):.2f} - {np.nanmax(ref_p[keep]):.2f}")

        variants = {"all": keep}
        if have_lc:
            key = (eta_w.shape, tuple(tr), str(crs))
            if key not in cache:
                cache[key] = vw.class_fractions(lc_path, classes, eta_w.shape, tr, crs)
            fr = cache[key]
            water = np.nan_to_num(fr["water"], nan=1.0)
            crop = np.nan_to_num(fr["cropland"], nan=0.0)
            land = keep & (water <= max_water)
            variants["cropland"] = land & (crop >= min_crop)

        results, crop_arrays, crop_quart = {}, None, None
        for name, sel in variants.items():
            if sel.sum() < 10:
                print(f"  [{name}] only {int(sel.sum())} cells; skipped.")
                continue
            a = (eta_w[sel], eta_p[sel], ret_w[sel], ref_p[sel])
            dec = decompose(*a)
            res = {
                "label": sc["label"], "variant": name, "n_cells": int(sel.sum()),
                "wapor_eta": float(a[0].mean()), "pysebal_eta": float(a[1].mean()),
                "wapor_ref": float(a[2].mean()), "pysebal_ref": float(a[3].mean()),
                "wapor_kc": float((a[0] / a[2]).mean()),
                "pysebal_kc": float((a[1] / a[3]).mean()),
                "r_kc": float(np.corrcoef(a[0] / a[2], a[1] / a[3])[0, 1]),
                **dec,
            }
            results[name] = res
            rows.append(res)
            if name == "cropland" or (name == "all" and not have_lc):
                crop_arrays, crop_quart = a, quartile_table(*a)
                for q in crop_quart:
                    bin_rows.append({"label": sc["label"], "variant": name, **q})

        if crop_arrays is not None:
            make_figure(sc["label"], crop_arrays, results, crop_quart,
                        ROOT / "docs" / "figures" / f"diagnostics_wapor_{sc['label']}.png")

    out_dir = ROOT / "data" / "outputs" / "validation"
    out_dir.mkdir(parents=True, exist_ok=True)
    for fname, data in [("wapor_diagnostics.csv", rows), ("wapor_diagnostics_quartiles.csv", bin_rows)]:
        if data:
            with open(out_dir / fname, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(data[0].keys()))
                w.writeheader()
                w.writerows(data)
            print(f"Saved {out_dir / fname}")

    print("\nMEANS (mm/day; kc dimensionless)")
    print(f"{'scene':<12}{'variant':<10}{'cells':>7}{'ETa W':>7}{'ETa P':>7}{'ref W':>7}"
          f"{'ref P':>7}{'kc W':>7}{'kc P':>7}{'r kc':>7}")
    for r_ in rows:
        print(f"{r_['label']:<12}{r_['variant']:<10}{r_['n_cells']:>7}{r_['wapor_eta']:>7.2f}"
              f"{r_['pysebal_eta']:>7.2f}{r_['wapor_ref']:>7.2f}{r_['pysebal_ref']:>7.2f}"
              f"{r_['wapor_kc']:>7.2f}{r_['pysebal_kc']:>7.2f}{r_['r_kc']:>7.2f}")
    print("\nDECOMPOSITION: PySEBAL vs WaPOR, geometric-mean difference (%)")
    print(f"{'scene':<12}{'variant':<10}{'ETa':>8}{'ref ET':>8}{'kc':>8}{'ref share':>11}")
    for r_ in rows:
        share = "n/a" if np.isnan(r_["share_from_ref_pct"]) else f"{r_['share_from_ref_pct']:.0f}%"
        print(f"{r_['label']:<12}{r_['variant']:<10}{r_['eta_diff_pct']:>+7.0f}%"
              f"{r_['ref_diff_pct']:>+7.0f}%{r_['kc_diff_pct']:>+7.0f}%{share:>11}")
    if bin_rows:
        print("\nBY WaPOR ETa QUARTILE (selection used for the figure)")
        print(f"{'scene':<12}{'Q':>3}{'WaPOR range':>14}{'n':>7}{'ETa W':>7}{'ETa P':>7}"
              f"{'bias':>7}{'kc W':>7}{'kc P':>7}")
        for b in bin_rows:
            print(f"{b['label']:<12}{b['quartile']:>3}{b['wapor_eta_range']:>14}{b['n']:>7}"
                  f"{b['wapor_eta']:>7.2f}{b['pysebal_eta']:>7.2f}{b['bias']:>+7.2f}"
                  f"{b['wapor_kc']:>7.2f}{b['pysebal_kc']:>7.2f}")


if __name__ == "__main__":
    main()