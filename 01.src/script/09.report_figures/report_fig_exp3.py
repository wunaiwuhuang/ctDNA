#!/usr/bin/env python3
# ============================================================================
# File     : report_fig_exp3.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Publication-style figures for Exp3: (1) M3a dual-source FN share
#            phase diagram across TF for all 2 UMI x 5 K facets with TF* marks;
#            (2) all-model TF* values and complete 50-group status matrices.
# Inputs   : data dict (exp3_fn_attribution.csv, exp3_tf_star.csv; read-only).
# Outputs  : 05.results/09.report_figures/exp3_fn_phase.{png,pdf} and
#            exp3_tf_star.{png,pdf}.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : make_exp3_fn_phase(data, out_dir, plt); make_exp3_tf_star(...)
# Notes    : Empty share fields (fn_total=0) are omitted, never treated as 0;
#            crossing_out_of_range is shown without numeric extrapolation.
# ============================================================================

from __future__ import annotations

from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from report_common import ReportError, figure_footer, parse_float, save_figure
from report_data import exp3_tfstar_m3a


TF_GRID = [10.0, 20.0, 35.0, 50.0, 75.0, 100.0, 200.0, 400.0, 800.0]
K_ORDER = [1, 5, 16, 32, 64]
TFSTAR_MODELS = ("M3a", "M1b", "M3b", "M3c", "M4b")
MODEL_COLORS = {
    "M3a": "#1f77b4", "M1b": "#ff7f0e", "M3b": "#2ca02c",
    "M3c": "#9467bd", "M4b": "#d62728",
}


def _m3a_facet(ax, rows: list, k_val: int, umi: str, tfstar: dict, show_legend: bool):
    """Plot share_phys/share_algo vs TF for one M3a K x UMI facet."""
    sub = [r for r in rows if r["model"] == "M3a" and int(r["K"]) == k_val
           and r["umi_mode"] == umi]
    if len(sub) != 9:
        raise ReportError("M3a facet rows != 9 for K={} {}".format(k_val, umi))
    sub = sorted(sub, key=lambda r: float(r["tf_ppm"]))
    tfs = np.array([float(r["tf_ppm"]) for r in sub])
    sp = np.array([np.nan if parse_float(r["share_phys"]) is None
                   else parse_float(r["share_phys"]) for r in sub])
    sa = np.array([np.nan if parse_float(r["share_algo"]) is None
                   else parse_float(r["share_algo"]) for r in sub])
    ax.plot(tfs, sp, marker="o", markersize=3.4, linewidth=1.35,
            color="#1f77b4", label="Share_phys")
    ax.plot(tfs, sa, marker="s", markersize=3.0, linewidth=1.2,
            color="#d62728", linestyle="--", label="Share_algo")
    ax.axhline(0.5, color="#888888", linestyle=":", linewidth=0.8)
    star = tfstar[(k_val, umi)]
    status = star["tf_star_status"]
    if status == "ok":
        tf_star = float(star["tf_star_ppm"])
        ax.axvline(tf_star, color="#222222", linestyle="--", linewidth=0.9, alpha=0.75)
        ax.plot([tf_star], [0.5], marker="*", markersize=10, color="#222222", zorder=6)
        ax.set_title("K={} {} | TF*={:.2f} ppm".format(k_val, umi.upper(), tf_star),
                     fontsize=8.4)
    else:
        ax.set_title("K={} {} | TF*: {}".format(k_val, umi.upper(), status),
                     fontsize=8.4)
    ax.set_xscale("log")
    ax.set_xlim(8.5, 950)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xticks([10, 35, 100, 400, 800])
    ax.set_xticklabels(["10", "35", "100", "400", "800"], fontsize=7.0)
    ax.tick_params(axis="y", labelsize=7.0)
    ax.grid(color="#eeeeee", linewidth=0.5)
    ax.set_axisbelow(True)
    if show_legend:
        ax.legend(loc="best", frameon=False, fontsize=6.8)


def make_exp3_fn_phase(data: dict, out_dir: Path, plt) -> list:
    """Create exp3_fn_phase.{png,pdf}: M3a 10-facet FN share phase diagram."""
    rows = data["table"]["exp3_fn_attribution"]
    if len(rows) != 450:
        raise ReportError("Exp3 main table must have 450 rows")
    tfstar = exp3_tfstar_m3a(data)
    fig, axes = plt.subplots(2, 5, figsize=(16.2, 7.3), sharey=True)
    for row_idx, umi in enumerate(("sscs", "duplex")):
        for col_idx, k_val in enumerate(K_ORDER):
            ax = axes[row_idx, col_idx]
            _m3a_facet(ax, rows, k_val, umi, tfstar, row_idx == 0 and col_idx == 0)
            if col_idx == 0:
                ax.set_ylabel("FN share (Share_phys / Share_algo)")
            if row_idx == 1:
                ax.set_xlabel("TF (ppm, log scale)")
            else:
                ax.set_xlabel("")
    fig.suptitle(
        "Exp3 phase diagram: M3a dual-source false-negative share vs TF "
        "(clean tumor-informed, input=30 ng, n=2000/point, 2 UMI x 5 K facets)",
        fontsize=12.4, y=0.985,
    )
    n_undef = sum(1 for r in rows if str(r["share_phys"]).strip() == "")
    n_tf_ok = sum(1 for r in data["table"]["exp3_tf_star"] if r["tf_star_status"] == "ok")
    n_tf_oor = sum(1 for r in data["table"]["exp3_tf_star"]
                   if r["tf_star_status"] == "crossing_out_of_range")
    note = (
        "Empty share rows (fn_total=0; {} of 450 model rows) are omitted from lines, not set to 0. "
        "Vertical dashed line + star marks TF* (Share_phys=0.5) where status=ok; "
        "TF* out-of-range is labelled without extrapolation. Full grid: {} ok / {} crossing_out_of_range "
        "of 50 TF* groups; all 450 rows are in exp3_fn_attribution.csv."
        .format(n_undef, n_tf_ok, n_tf_oor)
    )
    fig.text(0.01, 0.045, note, fontsize=7.3, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"], "sources: exp3_fn_attribution.csv (450 rows), exp3_tf_star.csv (50 rows)"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.055, right=0.99, top=0.90, bottom=0.14, hspace=0.38, wspace=0.18)
    return save_figure(fig, out_dir / "exp3_fn_phase")


def _tfstar_line_panel(ax, umi: str, tfstar_rows: list):
    """Top panel: ok TF* values vs K for all five models in one UMI."""
    for model in TFSTAR_MODELS:
        sub = sorted([r for r in tfstar_rows if r["umi_mode"] == umi and r["model"] == model],
                     key=lambda r: int(r["K"]))
        xs = [K_ORDER.index(int(r["K"])) for r in sub if r["tf_star_status"] == "ok"]
        ys = [float(r["tf_star_ppm"]) for r in sub if r["tf_star_status"] == "ok"]
        if xs:
            ax.plot(xs, ys, marker="o", markersize=5.2, linewidth=1.3,
                    color=MODEL_COLORS[model], label=model)
            if model == "M3a":
                for x, y in zip(xs, ys):
                    ax.annotate("{:.1f}".format(y), xy=(x, y), xytext=(0, 6),
                                textcoords="offset points", ha="center", fontsize=6.4,
                                color=MODEL_COLORS[model])
    oor = [r for r in tfstar_rows if r["umi_mode"] == umi
           and r["tf_star_status"] == "crossing_out_of_range"]
    oor_txt = ", ".join("{}(K={})".format(r["model"], r["K"]) for r in oor) or "none"
    ax.text(0.02, 0.02, "OOR (not extrapolated): " + oor_txt, transform=ax.transAxes,
            fontsize=6.6, color="#8b0000", va="bottom")
    ax.set_yscale("log")
    ax.set_ylim(7, 1300)
    ax.set_yticks([10, 30, 100, 300, 800])
    ax.set_yticklabels(["10", "30", "100", "300", "800"])
    ax.set_xticks(range(len(K_ORDER)))
    ax.set_xticklabels([str(k) for k in K_ORDER])
    ax.set_xlabel("K (tracking loci)")
    ax.set_ylabel("TF* (ppm, log scale; ok values only)")
    ax.set_title("TF* vs K: {} (ok values connected)".format(umi.upper()))
    ax.legend(loc="upper right", frameon=False, ncol=3, fontsize=6.8)
    ax.grid(which="both", color="#ececec", linewidth=0.5)
    ax.set_axisbelow(True)


def _tfstar_status_matrix(ax, rows: list, umi: str):
    """Bottom panel: complete 5 model x 5 K status/value matrix for one UMI."""
    ax.set_xlim(-0.5, len(K_ORDER) - 0.5)
    ax.set_ylim(-0.5, len(TFSTAR_MODELS) - 0.5)
    ax.invert_yaxis()
    for i, model in enumerate(TFSTAR_MODELS):
        for j, k_val in enumerate(K_ORDER):
            hits = [r for r in rows if r["umi_mode"] == umi and r["model"] == model
                    and int(r["K"]) == k_val]
            if len(hits) != 1:
                raise ReportError("TF* row missing for {} {} K={}".format(umi, model, k_val))
            row = hits[0]
            if row["tf_star_status"] == "ok":
                val = float(row["tf_star_ppm"])
                label = "{:.1f}".format(val)
                face = "#e8f1fb"
                txt_color = "#113355"
            else:
                label = "OOR"
                face = "#fde2e2"
                txt_color = "#a00000"
            ax.add_patch(Rectangle((j - 0.48, i - 0.45), 0.96, 0.90,
                                   facecolor=face, edgecolor="#cfcfcf", linewidth=0.8))
            ax.text(j, i, label, ha="center", va="center", fontsize=8.0, color=txt_color)
    ax.set_xticks(range(len(K_ORDER)))
    ax.set_xticklabels([str(k) for k in K_ORDER])
    ax.set_yticks(range(len(TFSTAR_MODELS)))
    ax.set_yticklabels(TFSTAR_MODELS)
    ax.set_xlabel("K (tracking loci)")
    ax.set_ylabel("Model")
    ax.set_title("All 50 TF* groups: values (ppm) / OOR ({})".format(umi.upper()))
    ax.tick_params(length=0)


def make_exp3_tf_star(data: dict, out_dir: Path, plt) -> list:
    """Create exp3_tf_star.{png,pdf}: 50-group TF* lines and status matrices."""
    rows = data["table"]["exp3_tf_star"]
    counts = {
        "ok": sum(r["tf_star_status"] == "ok" for r in rows),
        "oor": sum(r["tf_star_status"] == "crossing_out_of_range" for r in rows),
        "ins": sum(r["tf_star_status"] == "insufficient_points" for r in rows),
    }
    fig, axes = plt.subplots(2, 2, figsize=(14.2, 10.2))
    _tfstar_line_panel(axes[0, 0], "sscs", rows)
    _tfstar_line_panel(axes[0, 1], "duplex", rows)
    _tfstar_status_matrix(axes[1, 0], rows, "sscs")
    _tfstar_status_matrix(axes[1, 1], rows, "duplex")
    fig.suptitle(
        "Exp3 TF* phase boundary across 5 models x 5 K x 2 UMI (50 groups: "
        "{} ok, {} crossing_out_of_range, {} insufficient_points)".format(
            counts["ok"], counts["oor"], counts["ins"]),
        fontsize=12.4, y=0.985,
    )
    handles = [Line2D([0], [0], marker="o", color=MODEL_COLORS[m], label=m,
                      linewidth=1.2, markersize=5) for m in TFSTAR_MODELS]
    axes[0, 0].legend(handles=handles, loc="upper right", frameon=False, ncol=3, fontsize=7)
    note = (
        "Top panels show only ok TF* values connected across K; crossing_out_of_range groups are "
        "listed in-panel and shown as red OOR cells in the complete matrices below (no numeric "
        "extrapolation). TF*=400.0 ppm at K=16 Duplex for M3a/M3b/M4b is an exact share_phys=0.5 hit. "
        "Source: exp3_tf_star.csv (50 rows); clean tumor-informed, input=30 ng."
    )
    fig.text(0.01, 0.045, note, fontsize=7.3, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"], "source: exp3_tf_star.csv (50 groups; 38 ok / 12 out of range)"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.065, right=0.985, top=0.925, bottom=0.12, hspace=0.32, wspace=0.18)
    return save_figure(fig, out_dir / "exp3_tf_star")
