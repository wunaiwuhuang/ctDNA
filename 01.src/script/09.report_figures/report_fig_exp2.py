#!/usr/bin/env python3
# ============================================================================
# File     : report_fig_exp2.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Publication-style six-panel figure for Exp2: five CHIP filtering
#            strategies on the fixed 50-locus Panel (all rows): sensitivity,
#            specificity/test FPR band, Youden, uncalibrated vs recalibrated
#            FPR, recalibrated LoD95 status, and calibration threshold shift.
# Inputs   : data dict (exp2_chip_benefit.csv, exp2_calibration_fpr.csv,
#            exp2_metadata.json; read-only stable stage 07 tables).
# Outputs  : 05.results/09.report_figures/exp2_chip_benefit.{png,pdf}
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : make_exp2_chip_benefit(data, out_dir, plt)
# Notes    : English labels only; S0 test FPR 0.0050 below band and 4/5
#            in-band are stated explicitly; boundary LoD95 marked by *.
# ============================================================================

from __future__ import annotations

from pathlib import Path

import numpy as np
from matplotlib.patches import Patch

from report_common import ReportError, figure_footer, fmt_num, parse_float, save_figure
from report_data import GENE_GROUP_ORDER, STRATEGY_ORDER


SHORT = {
    "S0_none": "S0\nnone",
    "S1a_myeloid_blacklist": "S1a\nmyeloid BL",
    "S1b_aggressive_blacklist": "S1b\naggressive BL",
    "S2_wbc_300x": "S2\nWBC 300x",
    "S3_wbc_3000x": "S3\nWBC 3000x",
}


def _all_row(data: dict, strategy: str, tf: str) -> dict:
    """Return one Exp2 all-gene-group row for a strategy and TF."""
    rows = [r for r in data["table"]["exp2_chip_benefit"]
            if r["strategy"] == strategy and r["gene_group"] == "all"
            and float(r["tf"]) == float(tf)]
    if len(rows) != 1:
        raise ReportError("Exp2 all row not unique: {} {}".format(strategy, tf))
    return rows[0]


def _cal_row(data: dict, strategy: str) -> dict:
    """Return one strategy-level calibration row."""
    rows = [r for r in data["table"]["exp2_calibration_fpr"] if r["strategy"] == strategy]
    if len(rows) != 1:
        raise ReportError("Exp2 calibration row not unique: {}".format(strategy))
    return rows[0]


def _panel_sensitivity(ax, data: dict):
    """Panel A: all-row sensitivity at TF=0.2% and 0.4%."""
    x = np.arange(len(STRATEGY_ORDER))
    width = 0.36
    for pos, tf in enumerate(("0.002", "0.004")):
        vals = [float(_all_row(data, s, tf)["sensitivity"]) for s in STRATEGY_ORDER]
        bars = ax.bar(x + (pos - 0.5) * width, vals, width=width,
                      color=("#4c78a8", "#f58518")[pos],
                      label="TF {:.1f}%".format(float(tf) * 100.0))
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 0.018, fmt_num(val, 3),
                    ha="center", va="bottom", fontsize=6.8, rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels([SHORT[s] for s in STRATEGY_ORDER], fontsize=7.5)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("Sensitivity (all)")
    ax.set_title("A. Sensitivity at TF = 0.2% / 0.4%")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_specificity(ax, data: dict):
    """Panel B: horizontal specificity bars with true test-FPR annotation."""
    y = np.arange(len(STRATEGY_ORDER))
    spec = [float(_all_row(data, s, "0.002")["specificity"]) for s in STRATEGY_ORDER]
    fprs = [float(_cal_row(data, s)["test_fpr_chip"]) for s in STRATEGY_ORDER]
    in_band = [str(_cal_row(data, s)["test_in_band"]).lower() == "true"
               for s in STRATEGY_ORDER]
    colors = ["#4c78a8" if ok else "#d62728" for ok in in_band]
    xmin = 0.975
    widths = [v - xmin for v in spec]
    bars = ax.barh(y, widths, left=xmin, height=0.62, color=colors, alpha=0.88)
    short_ids = ["S0", "S1a", "S1b", "S2", "S3"]
    for idx, (spec_v, fpr, ok) in enumerate(zip(spec, fprs, in_band)):
        tag = "in-band" if ok else "below band"
        ax.text(spec_v + 0.0012, idx,
                "spec {:.4f} | test FPR {:.4f} ({})".format(spec_v, fpr, tag),
                va="center", ha="left", fontsize=6.5,
                color="#222222" if ok else "#8b0000")
    ax.set_yticks(y)
    ax.set_yticklabels(short_ids)
    ax.invert_yaxis()
    ax.set_xlim(xmin, 1.032)
    ax.set_xticks([0.98, 0.985, 0.99, 0.995, 1.0])
    ax.set_xlabel("Specificity (all, 1 - test FPR)")
    ax.set_title("B. Specificity / test FPR: 4/5 in band; S0 0.0050 below band")
    ax.grid(axis="x", color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_youden(ax, data: dict):
    """Panel C: all-row Youden index at both TFs."""
    x = np.arange(len(STRATEGY_ORDER))
    width = 0.36
    for pos, tf in enumerate(("0.002", "0.004")):
        vals = [float(_all_row(data, s, tf)["youden"]) for s in STRATEGY_ORDER]
        bars = ax.bar(x + (pos - 0.5) * width, vals, width=width,
                      color=("#4c78a8", "#f58518")[pos],
                      label="TF {:.1f}%".format(float(tf) * 100.0))
        for bar, val in zip(bars, vals):
            ax.text(bar.get_x() + bar.get_width() / 2, val + 0.015, fmt_num(val, 3),
                    ha="center", va="bottom", fontsize=6.6, rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels([SHORT[s] for s in STRATEGY_ORDER], fontsize=7.5)
    ax.set_ylim(0, 1.16)
    ax.set_ylabel("Youden index (all)")
    ax.set_title("C. Youden index at TF = 0.2% / 0.4%")
    ax.legend(loc="upper left", frameon=False)
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_fpr_impact(ax, data: dict):
    """Panel D: uncalibrated vs recalibrated test FPR on log scale."""
    x = np.arange(len(STRATEGY_ORDER))
    width = 0.36
    uncal = [float(_cal_row(data, s)["uncalibrated_fpr"]) for s in STRATEGY_ORDER]
    recal = [float(_cal_row(data, s)["test_fpr_chip"]) for s in STRATEGY_ORDER]
    ax.axhspan(0.0075, 0.0125, color="#b8e6b8", alpha=0.55, label="validation band")
    ax.axhline(0.01, color="#2e7d32", linestyle="--", linewidth=1.0)
    bars1 = ax.bar(x - width / 2, uncal, width=width, color="#d62728", alpha=0.85,
                   label="uncalibrated FPR (no-CHIP threshold)")
    bars2 = ax.bar(x + width / 2, recal, width=width, color="#4c78a8",
                   label="recalibrated test FPR")
    for bar, val in zip(bars1, uncal):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12, "{:.4f}".format(val),
                ha="center", va="bottom", fontsize=6.4, color="#8b1a1a")
    for bar, val, ok in zip(bars2, recal, [str(_cal_row(data, s)["test_in_band"]).lower() == "true"
                                           for s in STRATEGY_ORDER]):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12,
                "{:.4f}{}".format(val, "" if ok else "*"), ha="center", va="bottom",
                fontsize=6.4, color="#1a3d6d" if ok else "#b00000")
    ax.set_yscale("log")
    ax.set_ylim(0.0035, 0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([SHORT[s] for s in STRATEGY_ORDER], fontsize=7.5)
    ax.set_ylabel("Test FPR (log scale)")
    ax.set_title("D. Uncalibrated specificity shock vs recalibrated test FPR")
    ax.legend(loc="upper right", frameon=True, framealpha=0.9, fontsize=7.2)
    ax.grid(axis="y", which="both", color="#ececec", linewidth=0.5)
    ax.set_axisbelow(True)


def _panel_lod(ax, data: dict):
    """Panel E: recalibrated LoD95 by strategy x gene_group with status."""
    rows = data["table"]["exp2_chip_benefit"]
    offsets = {"myeloid_chip": -0.21, "chip_driver_overlap": -0.07,
               "lung_specific": 0.07, "all": 0.21}
    colors = {"myeloid_chip": "#1f77b4", "chip_driver_overlap": "#ff7f0e",
              "lung_specific": "#2ca02c", "all": "#000000"}
    markers = {"myeloid_chip": "o", "chip_driver_overlap": "s",
               "lung_specific": "D", "all": "*"}
    for idx, strategy in enumerate(STRATEGY_ORDER):
        for group in GENE_GROUP_ORDER:
            hit = [r for r in rows if r["strategy"] == strategy and r["gene_group"] == group
                   and float(r["tf"]) == 0.002]
            if len(hit) != 1:
                raise ReportError("Exp2 LoD row missing")
            row = hit[0]
            lod = float(row["recalibrated_lod95_ppm"])
            xpos = idx + offsets[group]
            if row["recalibrated_lod95_status"] == "ok":
                ax.plot([xpos], [lod], marker=markers[group], color=colors[group],
                        markersize=7 if group != "all" else 10, linestyle="none")
            else:
                ax.plot([xpos], [lod], marker="^", markersize=6, markerfacecolor="white",
                        markeredgecolor=colors[group], markeredgewidth=1.1, linestyle="none")
    s3_text = (
        "S3 ok (ppm): myeloid 238.2, overlap 249.1,\n"
        "lung 238.4, all 242.0 (CI [234.5, 250.3])"
    )
    ax.text(0.015, 0.975, s3_text, transform=ax.transAxes, va="top", fontsize=6.5,
            bbox={"facecolor": "white", "edgecolor": "#cccccc", "alpha": 0.9})
    ax.axhline(800.0, color="#777777", linestyle=":", linewidth=0.9)
    ax.text(0.02, 880.0, "800* = boundary_gt_max (clipped; not exact LoD)",
            fontsize=7.0, color="#555555")
    ax.set_yscale("log")
    ax.set_ylim(150, 1500)
    ax.set_yticks([200, 300, 500, 800])
    ax.set_yticklabels(["200", "300", "500", "800"])
    ax.set_xticks(range(len(STRATEGY_ORDER)))
    ax.set_xticklabels([SHORT[s] for s in STRATEGY_ORDER], fontsize=7.5)
    ax.set_ylabel("Recalibrated LoD95 (ppm, log scale)")
    ax.set_title("E. Recalibrated LoD95 (S3 ok; others 800* boundary_gt_max)")
    handles = [Patch(facecolor=colors[g], label=g) for g in GENE_GROUP_ORDER]
    handles.append(Patch(facecolor="white", edgecolor="#555555", label="open ^ = boundary_gt_max"))
    ax.legend(handles=handles, loc="center left", frameon=True, framealpha=0.92,
              fontsize=6.4, ncol=2)
    ax.grid(axis="y", which="both", color="#ececec", linewidth=0.5)
    ax.set_axisbelow(True)


def _panel_thresholds(ax, data: dict):
    """Panel F: CHIP-calibrated vs no-CHIP threshold magnitude."""
    x = np.arange(len(STRATEGY_ORDER))
    recal = [float(_cal_row(data, s)["threshold_recalibrated"]) for s in STRATEGY_ORDER]
    nochip = [float(_cal_row(data, s)["threshold_nochip"]) for s in STRATEGY_ORDER]
    width = 0.36
    bars1 = ax.bar(x - width / 2, recal, width=width, color="#9467bd",
                   label="CHIP-containing calibration threshold")
    bars2 = ax.bar(x + width / 2, nochip, width=width, color="#7f7f7f",
                   label="no-CHIP calibration threshold")
    for bar, val in zip(bars1, recal):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12, "{:.1f}".format(val),
                ha="center", va="bottom", fontsize=6.4)
    for bar, val in zip(bars2, nochip):
        ax.text(bar.get_x() + bar.get_width() / 2, val * 1.12, "{:.2f}".format(val),
                ha="center", va="bottom", fontsize=6.2, rotation=90)
    ax.set_yscale("log")
    ax.set_ylim(2.0, 7000)
    ax.set_xticks(x)
    ax.set_xticklabels([SHORT[s] for s in STRATEGY_ORDER], fontsize=7.5)
    ax.set_ylabel("M3a threshold (log scale)")
    ax.set_title("F. Threshold inflation under CHIP-containing nulls")
    ax.legend(loc="upper right", frameon=True, framealpha=0.9, fontsize=6.8)
    ax.grid(axis="y", which="both", color="#ececec", linewidth=0.5)
    ax.set_axisbelow(True)


def make_exp2_chip_benefit(data: dict, out_dir: Path, plt) -> list:
    """Create exp2_chip_benefit.{png,pdf}: six-panel Exp2 strategy comparison."""
    fig, axes = plt.subplots(2, 3, figsize=(15.6, 9.4))
    _panel_sensitivity(axes[0, 0], data)
    _panel_specificity(axes[0, 1], data)
    _panel_youden(axes[0, 2], data)
    _panel_fpr_impact(axes[1, 0], data)
    _panel_lod(axes[1, 1], data)
    _panel_thresholds(axes[1, 2], data)
    fig.suptitle(
        "Exp2: CHIP filtering strategy benefit on fixed 50-locus Panel (M3a, clean SSCS, 30 ng; "
        "CHIP prevalence 0.45, weights 4/2/1; all rows)",
        fontsize=12.2, y=0.985,
    )
    note = (
        "All panels use 'all' rows or strategy-level calibration rows; specificity = 1 - test FPR. "
        "S0 test FPR 0.0050 (25/5000) is below [0.0075, 0.0125], so 4/5 strategies are in-band. "
        "Recalibrated LoD95 is strategy x gene_group and repeated across TF rows; S3 four groups ok "
        "(all 241.97 ppm), other strategies 800* = boundary_gt_max (not exact LoD)."
    )
    fig.text(0.01, 0.042, note, fontsize=7.4, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"], "sources: exp2_chip_benefit.csv (40 rows), exp2_calibration_fpr.csv (5 rows)"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.05, right=0.985, top=0.925, bottom=0.15, hspace=0.48, wspace=0.25)
    return save_figure(fig, out_dir / "exp2_chip_benefit")
