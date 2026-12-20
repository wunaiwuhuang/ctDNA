#!/usr/bin/env python3
# ============================================================================
# File     : report_fig_exp1.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Publication-style figures for Exp1A (LoD95 clean vs complex with
#            CI, boundary and test-FPR status) and Exp1B (full K x input x UMI
#            sensitivity grid summary) from stable stage 06 CSV tables.
# Inputs   : data dict from report_data.load_report_data (read-only tables).
# Outputs  : 05.results/09.report_figures/exp1_lod95.{png,pdf} and
#            exp1b_sensitivity.{png,pdf}; no large arrays written.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : make_exp1_lod95(data, out_dir, plt); make_exp1b_sensitivity(...)
# Notes    : English labels only (DejaVu Sans); generation date and config
#            md5 prefixes are embedded in every figure footer.
# ============================================================================

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import NullFormatter

from report_common import ReportError, figure_footer, fmt_num, parse_float, save_figure
from report_data import MODEL_ORDER


def _exp1a_band_map(data: dict) -> dict:
    """Return {(regime, model): in_band_bool} from the calibration CSV."""
    out = {}
    for row in data["table"]["exp1_calibration_fpr"]:
        if row["experiment"] == "exp1a":
            out[(row["regime"], row["model"])] = row["fpr_band_status"] == "in_band"
    if len(out) != 16:
        raise ReportError("expected 16 Exp1A calibration rows, found {}".format(len(out)))
    return out


def _plot_lod_point(ax, row, y_pos, color, in_band, label_dy):
    """Draw one Exp1A point with CI, boundary and band-status markers."""
    lod = float(row["lod95_ppm"])
    status = row["lod95_status"]
    if status == "boundary_gt_max":
        ax.plot([lod], [y_pos], marker=">", markersize=9, markerfacecolor="white",
                markeredgecolor=color, markeredgewidth=1.4, linestyle="none", zorder=4)
        ax.annotate("800*", xy=(lod, y_pos), xytext=(8, 0),
                    textcoords="offset points", fontsize=7.5, color=color, va="center")
        return
    if status != "ok":
        raise ReportError("unexpected Exp1A status in figure: {}".format(status))
    lo = parse_float(row["lod95_ci_low_ppm"])
    hi = parse_float(row["lod95_ci_high_ppm"])
    xerr = None if lo is None or hi is None else [[lod - lo], [hi - lod]]
    marker = "o" if in_band else "X"
    ax.errorbar([lod], [y_pos], xerr=xerr, fmt=marker, markersize=6.5 if in_band else 8,
                color=color, ecolor=color, elinewidth=1.2, capsize=2.5,
                markerfacecolor=color if in_band else "white",
                markeredgewidth=1.3, zorder=4)
    label = fmt_num(lod, 1) + ("" if in_band else "#")
    ax.annotate(label, xy=(lod, y_pos), xytext=(0, label_dy), textcoords="offset points",
                fontsize=7.3, color=color, va="center", ha="center",
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 0.4})


def make_exp1_lod95(data: dict, out_dir: Path, plt) -> list:
    """Create exp1_lod95.{png,pdf}: Exp1A 16-row clean vs complex comparison."""
    band_map = _exp1a_band_map(data)
    rows = data["table"]["exp1_lod95"]
    fig, ax = plt.subplots(figsize=(10.2, 5.4))
    colors = {"clean": "#1f77b4", "complex": "#d62728"}
    offsets = {"clean": 0.17, "complex": -0.17}
    label_dys = {"clean": 11, "complex": -12}
    for idx, model in enumerate(MODEL_ORDER):
        for regime in ("clean", "complex"):
            row = next(r for r in rows if r["model"] == model and r["regime"] == regime)
            y_pos = idx + offsets[regime]
            _plot_lod_point(ax, row, y_pos, colors[regime],
                            band_map[(regime, model)], label_dys[regime])
    ax.set_xscale("log")
    ax.set_xlim(100, 1120)
    ax.set_xticks([100, 200, 300, 500, 800])
    ax.set_xticklabels(["100", "200", "300", "500", "800"])
    ax.set_yticks(range(len(MODEL_ORDER)))
    ax.set_yticklabels(MODEL_ORDER)
    ax.invert_yaxis()
    ax.set_xlabel("LoD95 (ppm; log scale; boundary_gt_max clipped at 800 ppm)")
    ax.set_ylabel("Caller model")
    ax.grid(axis="x", which="major", color="#dddddd", linewidth=0.7)
    ax.set_axisbelow(True)
    ax.set_title(
        "Exp1A: LoD95 in clean vs complex tumor-informed scenarios "
        "(K=16, 30 ng, SSCS; test FPR in-band 14/16)"
    )
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#1f77b4",
               markeredgecolor="#1f77b4", markersize=6.5, label="clean, test FPR in-band"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#d62728",
               markeredgecolor="#d62728", markersize=6.5, label="complex, test FPR in-band"),
        Line2D([0], [0], marker="X", color="none", markerfacecolor="white",
               markeredgecolor="#d62728", markeredgewidth=1.4, markersize=7,
               label="complex, test FPR out of band (#)"),
        Line2D([0], [0], marker=">", color="none", markerfacecolor="white",
               markeredgecolor="#555555", markeredgewidth=1.3, markersize=8,
               label="boundary_gt_max (800*, clipped; not exact LoD)"),
    ]
    ax.legend(handles=handles, loc="upper left", frameon=True, framealpha=0.92, ncol=2)
    note = (
        "Out-of-band test FPR: complex M1b 0.0010 (5/5000), M3c 0.0008 (4/5000), "
        "both below the band [0.0075, 0.0125]. Boundary_gt_max rows have no CI; "
        "CI bars are 500-iteration within-grid bootstrap 95% CI for ok rows."
    )
    fig.text(0.01, 0.065, note, fontsize=7.4, color="#333333", wrap=True)
    fig.text(0.01, 0.012, figure_footer(
        data["snapshot"], "source: exp1_lod95.csv; status counts 5 boundary_gt_max / 11 ok"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.09, right=0.98, top=0.92, bottom=0.19)
    return save_figure(fig, out_dir / "exp1_lod95")


def _exp1b_matrix(rows: list, umi: str, key_fn):
    """Build a 5x4 matrix over K values (rows) and input ng (cols)."""
    k_vals = [1, 5, 16, 32, 64]
    input_vals = [10.0, 20.0, 30.0, 50.0]
    mat = np.zeros((len(k_vals), len(input_vals)), dtype=float)
    for i, k_val in enumerate(k_vals):
        for j, inp in enumerate(input_vals):
            sub = [r for r in rows if r["umi_mode"] == umi and int(r["K"]) == k_val
                   and float(r["input_ng"]) == inp]
            mat[i, j] = key_fn(sub)
    return mat


def _plot_ok_heatmap(ax, rows, umi: str):
    """Panel: number of ok models (out of 8) per K x input condition."""
    mat = _exp1b_matrix(rows, umi, lambda sub: sum(r["lod95_status"] == "ok" for r in sub))
    im = ax.imshow(mat, origin="lower", aspect="auto", cmap="viridis", vmin=0, vmax=8)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = int(mat[i, j])
            ax.text(j, i, "{}/8".format(val), ha="center", va="center",
                    fontsize=8, color="white" if val < 5 else "black")
    ax.set_xticks(range(4))
    ax.set_xticklabels(["10", "20", "30", "50"])
    ax.set_yticks(range(5))
    ax.set_yticklabels(["1", "5", "16", "32", "64"])
    ax.set_xlabel("cfDNA input (ng)")
    ax.set_ylabel("K (tracking loci)")
    ax.set_title("ok models per condition: {} ({} ok rows)".format(
        umi.upper(), int(mat.sum())))
    return im


def _plot_m3a_heatmap(ax, rows, umi: str, plt):
    """Panel: M3a LoD95 heatmap with boundary cells annotated 800*."""
    k_vals = [1, 5, 16, 32, 64]
    input_vals = [10.0, 20.0, 30.0, 50.0]
    mat = np.full((5, 4), np.nan)
    status = [["" for _ in range(4)] for _ in range(5)]
    for i, k_val in enumerate(k_vals):
        for j, inp in enumerate(input_vals):
            sub = [r for r in rows if r["umi_mode"] == umi and int(r["K"]) == k_val
                   and float(r["input_ng"]) == inp and r["model"] == "M3a"]
            if len(sub) != 1:
                raise ReportError("M3a row missing for Exp1B condition")
            row = sub[0]
            status[i][j] = row["lod95_status"]
            if row["lod95_status"] == "ok":
                mat[i, j] = np.log10(float(row["lod95_ppm"]))
    cmap = plt.get_cmap("magma").copy()
    cmap.set_bad("#c8c8c8")
    im = ax.imshow(mat, origin="lower", aspect="auto", cmap=cmap, vmin=1.4, vmax=np.log10(800))
    for i in range(5):
        for j in range(4):
            sub = [r for r in rows if r["umi_mode"] == umi and int(r["K"]) == k_vals[i]
                   and float(r["input_ng"]) == input_vals[j] and r["model"] == "M3a"]
            val = float(sub[0]["lod95_ppm"])
            label = "800*" if status[i][j] != "ok" else "{:.1f}".format(val)
            color = "black" if status[i][j] != "ok" else "white"
            if status[i][j] == "ok" and mat[i, j] > 2.75:
                color = "black"
            ax.text(j, i, label, ha="center", va="center", fontsize=7.6, color=color)
            if status[i][j] != "ok":
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False,
                                       edgecolor="#666666", hatch="///", linewidth=0.6))
    ax.set_xticks(range(4))
    ax.set_xticklabels(["10", "20", "30", "50"])
    ax.set_yticks(range(5))
    ax.set_yticklabels(["1", "5", "16", "32", "64"])
    ax.set_xlabel("cfDNA input (ng)")
    ax.set_ylabel("K (tracking loci)")
    ax.set_title("M3a LoD95 (ppm; * = boundary_gt_max): {}".format(umi.upper()))
    return im


def _plot_ok_by_k(ax, rows):
    """Panel: grouped ok-row counts by K for SSCS vs Duplex."""
    k_vals = ["1", "5", "16", "32", "64"]
    x = np.arange(len(k_vals))
    width = 0.36
    colors = {"sscs": "#4c78a8", "duplex": "#f58518"}
    for pos, umi in enumerate(("sscs", "duplex")):
        counts = []
        for k_val in k_vals:
            sub = [r for r in rows if r["umi_mode"] == umi and r["K"] == k_val]
            counts.append(sum(r["lod95_status"] == "ok" for r in sub))
        offset = (pos - 0.5) * width
        bars = ax.bar(x + offset, counts, width=width, color=colors[umi],
                      label=umi.upper(), edgecolor="white")
        for bar, val in zip(bars, counts):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 0.45, str(val),
                    ha="center", va="bottom", fontsize=7.2, color="#333333")
    ax.set_xticks(x)
    ax.set_xticklabels(k_vals)
    ax.set_ylim(0, 35)
    ax.set_xlabel("K (tracking loci)")
    ax.set_ylabel("ok rows (max 32 per UMI)")
    ax.set_title("ok rows by K: SSCS vs Duplex")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)


def _plot_ref_condition(ax, rows):
    """Panel: all 8 model LoD95 at K=16, 30 ng, SSCS vs Duplex."""
    x = np.arange(len(MODEL_ORDER))
    width = 0.36
    colors = {"sscs": "#4c78a8", "duplex": "#f58518"}
    for pos, umi in enumerate(("sscs", "duplex")):
        offset = (pos - 0.5) * width
        for idx, model in enumerate(MODEL_ORDER):
            hit = [r for r in rows if r["model"] == model and r["K"] == "16"
                   and float(r["input_ng"]) == 30.0 and r["umi_mode"] == umi]
            if len(hit) != 1:
                raise ReportError("missing Exp1B reference row")
            row = hit[0]
            lod = float(row["lod95_ppm"])
            if row["lod95_status"] == "ok":
                lo = parse_float(row["lod95_ci_low_ppm"])
                hi = parse_float(row["lod95_ci_high_ppm"])
                yerr = None if lo is None else [[lod - lo], [hi - lod]]
                ax.errorbar([idx + offset], [lod], yerr=yerr, fmt="o", markersize=4.5,
                            color=colors[umi], ecolor=colors[umi], elinewidth=1.0,
                            capsize=1.8)
            else:
                ax.plot([idx + offset], [lod], marker="v", markersize=5.5,
                        markerfacecolor="white", markeredgecolor=colors[umi],
                        linestyle="none")
    ax.axhline(800.0, color="#999999", linestyle=":", linewidth=0.9)
    ax.set_yscale("log")
    ax.set_ylim(150, 1100)
    ax.set_yticks([200, 300, 500, 800])
    ax.set_yticklabels(["200", "300", "500", "800"])
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_xticks(x)
    ax.set_xticklabels(MODEL_ORDER, rotation=45, ha="right")
    ax.set_ylabel("LoD95 (ppm, log scale)")
    ax.set_title("Reference K=16, 30 ng: all 8 models")
    ax.plot([], [], "o", color="#4c78a8", label="SSCS")
    ax.plot([], [], "o", color="#f58518", label="Duplex")
    ax.legend(loc="upper right", frameon=False, ncol=2)
    ax.grid(axis="y", which="both", color="#e8e8e8", linewidth=0.5)
    ax.set_axisbelow(True)


def make_exp1b_sensitivity(data: dict, out_dir: Path, plt) -> list:
    """Create exp1b_sensitivity.{png,pdf}: six-panel summary of 320 rows."""
    rows = data["table"]["exp1b_sensitivity"]
    summary = {
        "ok": sum(r["lod95_status"] == "ok" for r in rows),
        "bd": sum(r["lod95_status"] == "boundary_gt_max" for r in rows),
    }
    fig, axes = plt.subplots(2, 3, figsize=(15.4, 8.8))
    _plot_ok_heatmap(axes[0, 0], rows, "sscs")
    _plot_ok_heatmap(axes[0, 1], rows, "duplex")
    im_c = _plot_m3a_heatmap(axes[0, 2], rows, "sscs", plt)
    fig.colorbar(im_c, ax=axes[0, 2], fraction=0.046, pad=0.03, label="log10 LoD95 (ppm)")
    im_d = _plot_m3a_heatmap(axes[1, 0], rows, "duplex", plt)
    fig.colorbar(im_d, ax=axes[1, 0], fraction=0.046, pad=0.03, label="log10 LoD95 (ppm)")
    _plot_ok_by_k(axes[1, 1], rows)
    _plot_ref_condition(axes[1, 2], rows)
    fig.suptitle(
        "Exp1B sensitivity (clean tumor-informed baseline, all 40 conditions x 8 models = 320 rows; "
        "status: {} ok / {} boundary_gt_max)".format(summary["ok"], summary["bd"]),
        fontsize=12.5, y=0.985,
    )
    note = (
        "Panels: top-left/top-middle = number of ok models per K x input condition for SSCS/Duplex; "
        "top-right/bottom-left = M3a LoD95 heatmaps across all 40 conditions (800* = boundary_gt_max, "
        "not exact LoD); bottom-middle = ok rows by K; bottom-right = all 8 models at K=16, 30 ng "
        "(open triangles = boundary_gt_max). Full 320-row values/CI/status are in "
        "exp1b_sensitivity.csv; no grid reduction applied."
    )
    fig.text(0.01, 0.045, note, fontsize=7.6, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"], "source: exp1b_sensitivity.csv (320 rows; 5 K x 4 input x 2 UMI x 8 models)"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.05, right=0.975, top=0.925, bottom=0.13, hspace=0.42, wspace=0.28)
    return save_figure(fig, out_dir / "exp1b_sensitivity")
