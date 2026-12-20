#!/usr/bin/env python3
# ============================================================================
# File     : report_fig_meta.py
# Stage    : 09.report_figures (01.src/script/09.report_figures/)
# Purpose  : Publication-style figures for (1) B8 feature importance and M4a
#            coefficients from model_metadata.json, and (2) independent
#            calibration/test FPR verification summary for Exp1A (16),
#            Exp2 (5 strategies) and Exp3 (90 records), showing out-of-band
#            points explicitly.
# Inputs   : data dict (model_metadata.json and three calibration CSVs).
# Outputs  : 05.results/09.report_figures/feature_importance.{png,pdf} and
#            calibration_fpr.{png,pdf}.
# Host     : hku-sbms-spgpu (no absolute paths hardcoded)
# Usage    : make_feature_importance(data, out_dir, plt); make_calibration_fpr(...)
# Notes    : English labels only; exact numbers are read from stable sources.
# ============================================================================

from __future__ import annotations

from pathlib import Path

import numpy as np
from matplotlib.lines import Line2D

from report_common import ReportError, figure_footer, save_figure
from report_data import MODEL_ORDER, exp3_cal_summary


def make_feature_importance(data: dict, out_dir: Path, plt) -> list:
    """Create feature_importance.{png,pdf}: M4b gain/weight and M4a coefficients."""
    meta = data["docs"]["model_metadata"]
    names = list(meta["feature_contract"]["b8_names"])
    m4a = meta["model_specs"]["M4a"]
    m4b = meta["model_specs"]["M4b"]
    coeffs = [float(v) for v in m4a["coefficients"]]
    gains = [float(v) for v in m4b["gain"]]
    weights = [float(v) for v in m4b["weight"]]
    if not (len(names) == len(coeffs) == len(gains) == len(weights) == 8):
        raise ReportError("feature metadata length mismatch (expected 8 B8 features)")
    fig, axes = plt.subplots(1, 2, figsize=(14.2, 5.8), sharey=True)
    y = np.arange(len(names))
    top = max(range(len(gains)), key=lambda i: gains[i])
    axes[0].barh(y, gains, color="#4c78a8", alpha=0.88)
    for idx, (gain, weight) in enumerate(zip(gains, weights)):
        axes[0].text(gain + max(gains) * 0.012, idx,
                     "{:.2f}  (weight {:.0f})".format(gain, weight),
                     va="center", fontsize=7.4, color="#222222")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(names)
    axes[0].invert_yaxis()
    axes[0].set_xlim(0, max(gains) * 1.38)
    axes[0].set_xlabel("M4b XGBoost gain (annotation: weight)")
    axes[0].set_title("A. M4b gain / weight by B8 feature order")
    axes[0].grid(axis="x", color="#e8e8e8", linewidth=0.6)
    axes[0].set_axisbelow(True)
    colors = ["#2e7d32" if c >= 0 else "#c62828" for c in coeffs]
    axes[1].barh(y, coeffs, color=colors, alpha=0.88)
    for idx, coeff in enumerate(coeffs):
        offset = 0.06 if coeff >= 0 else -0.06
        ha = "left" if coeff >= 0 else "right"
        axes[1].text(coeff + offset, idx, "{:.3f}".format(coeff),
                     va="center", ha=ha, fontsize=7.4, color="#222222")
    axes[1].axvline(0.0, color="#333333", linewidth=0.9)
    axes[1].set_xlim(-5.1, 3.5)
    axes[1].set_xlabel("M4a logistic regression coefficient (log-odds per feature unit)")
    axes[1].set_title("B. M4a coefficients (intercept {:.3f})".format(float(m4a["intercept"])))
    axes[1].grid(axis="x", color="#e8e8e8", linewidth=0.6)
    axes[1].set_axisbelow(True)
    fig.suptitle(
        "B8 feature importance: M4b gain/weight and M4a coefficients "
        "(OOD light training design: mild kappa=10, CHIP 4.375%, no WBC; n=20,000)",
        fontsize=11.8, y=0.985,
    )
    note = (
        "B8 primary features (A12 sensitivity set not used in training or models). Top M4b feature: "
        "{} gain {:.2f}, weight {:.0f}. M4b training ROC AUC {:.6f}; M4a training ROC AUC {:.6f}; "
        "no early stopping; test data never used for thresholds or hyperparameters.".format(
            names[top], gains[top], weights[top],
            float(m4b["training_metrics"]["roc_auc"]),
            float(m4a["training_metrics"]["roc_auc"]),
        )
    )
    fig.text(0.01, 0.045, note, fontsize=7.4, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"], "source: 05.results/04.features_ml/model_metadata.json"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.13, right=0.98, top=0.87, bottom=0.17, wspace=0.12)
    return save_figure(fig, out_dir / "feature_importance")


def _panel_exp1a(ax, data: dict):
    """Panel A: Exp1A 16 test-FPR points against the validation band."""
    rows = [r for r in data["table"]["exp1_calibration_fpr"] if r["experiment"] == "exp1a"]
    if len(rows) != 16:
        raise ReportError("expected 16 Exp1A calibration rows")
    ax.axhspan(0.0075, 0.0125, color="#b8e6b8", alpha=0.55)
    ax.axhline(0.01, color="#2e7d32", linestyle="--", linewidth=0.9)
    reg_off = {"clean": -0.16, "complex": 0.16}
    reg_color = {"clean": "#1f77b4", "complex": "#d62728"}
    n_in = 0
    for idx, model in enumerate(MODEL_ORDER):
        for regime in ("clean", "complex"):
            row = next(r for r in rows if r["model"] == model and r["regime"] == regime)
            fpr = float(row["empirical_fpr_test"])
            x = idx + reg_off[regime]
            ok = row["fpr_band_status"] == "in_band"
            n_in += int(ok)
            marker = "o" if ok else "X"
            ax.plot([x], [fpr], marker=marker, markersize=6.5 if ok else 9,
                    markerfacecolor=reg_color[regime] if ok else "white",
                    markeredgecolor=reg_color[regime], markeredgewidth=1.4,
                    linestyle="none")
            if not ok:
                label = "{} {} {:.4f}".format(regime, model, fpr)
                ax.annotate(label, xy=(x, fpr), xytext=(8, 22),
                            textcoords="offset points", fontsize=6.8, color="#8b0000",
                            arrowprops={"arrowstyle": "->", "color": "#8b0000", "lw": 0.8})
    ax.set_xticks(range(len(MODEL_ORDER)))
    ax.set_xticklabels(MODEL_ORDER)
    ax.set_ylim(0.0, 0.0155)
    ax.set_ylabel("Test FPR")
    ax.set_title("A. Exp1A test FPR: {}/16 in band; 2 below band".format(n_in))
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#1f77b4",
               label="clean (in band)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#d62728",
               label="complex (in band)"),
        Line2D([0], [0], marker="X", color="none", markerfacecolor="white",
               markeredgecolor="#d62728", label="out of band"),
    ]
    ax.legend(handles=handles, loc="upper right", frameon=True, framealpha=0.92, fontsize=7)
    ax.grid(axis="y", color="#e8e8e8", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_exp2(ax, data: dict):
    """Panel B: Exp2 five-strategy test FPR against the validation band."""
    rows = data["table"]["exp2_calibration_fpr"]
    if len(rows) != 5:
        raise ReportError("expected 5 Exp2 calibration rows")
    ax.axhspan(0.0075, 0.0125, color="#b8e6b8", alpha=0.55)
    ax.axhline(0.01, color="#2e7d32", linestyle="--", linewidth=0.9)
    short = ["S0", "S1a", "S1b", "S2", "S3"]
    n_in = 0
    for idx, row in enumerate(rows):
        fpr = float(row["test_fpr_chip"])
        ok = str(row["test_in_band"]).lower() == "true"
        n_in += int(ok)
        ax.plot([idx], [fpr], marker="o" if ok else "X", markersize=8 if ok else 10,
                markerfacecolor="#1f77b4" if ok else "white",
                markeredgecolor="#1f77b4" if ok else "#d62728",
                markeredgewidth=1.5, linestyle="none")
        ax.annotate("{:.4f}{}".format(fpr, "" if ok else " (below band)"),
                    xy=(idx, fpr), xytext=(0, 12 if ok else 16),
                    textcoords="offset points", ha="center",
                    fontsize=7.2, color="#222222" if ok else "#8b0000")
    ax.set_xticks(range(5))
    ax.set_xticklabels(short)
    ax.set_xlim(-0.5, 4.5)
    ax.set_ylim(0.0, 0.0165)
    ax.set_ylabel("Test FPR")
    ax.set_title("B. Exp2 strategy test FPR (n=5000): {}/5 in band".format(n_in))
    ax.grid(axis="y", color="#e8e8e8", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_exp3(ax, data: dict):
    """Panel C: all 90 Exp3 test-FPR records colored by band status."""
    rows = data["table"]["exp3_calibration_fpr"]
    summary = exp3_cal_summary(data)
    ax.axhspan(0.0075, 0.0125, color="#b8e6b8", alpha=0.55)
    ax.axhline(0.01, color="#2e7d32", linestyle="--", linewidth=0.9)
    xs = np.arange(1, len(rows) + 1)
    vals = [float(r["test_fpr"]) for r in rows]
    low = [v < 0.0075 for v in vals]
    high = [v > 0.0125 for v in vals]
    for idx, val in enumerate(vals):
        if low[idx]:
            marker, color = "v", "#d62728"
        elif high[idx]:
            marker, color = "^", "#ff7f0e"
        else:
            marker, color = "o", "#1f77b4"
        ax.plot([xs[idx]], [val], marker=marker, markersize=4.2, color=color,
                linestyle="none", alpha=0.9)
    ax.text(0.02, 0.96,
            "in band {}/{} | below {}/{} | above {}/{} | max {:.4f}".format(
                summary["in_band"], summary["total"], summary["out_low"], summary["total"],
                summary["out_high"], summary["total"], summary["max_test_fpr"]),
            transform=ax.transAxes, fontsize=7.6, va="top",
            bbox={"facecolor": "white", "alpha": 0.85, "edgecolor": "#cccccc"})
    ax.set_xlim(0, len(rows) + 1)
    ax.set_ylim(0.0, 0.0175)
    ax.set_xlabel("Exp3 calibration/test records (90 rows: main 50 + input 40)")
    ax.set_ylabel("Test FPR")
    ax.set_title("C. Exp3 test FPR: {}/90 in band, 37 out of band".format(summary["in_band"]))
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#1f77b4",
               label="in band ({})".format(summary["in_band"])),
        Line2D([0], [0], marker="v", color="none", markerfacecolor="#d62728",
               label="below band ({})".format(summary["out_low"])),
        Line2D([0], [0], marker="^", color="none", markerfacecolor="#ff7f0e",
               label="above band ({})".format(summary["out_high"])),
    ]
    ax.legend(handles=handles, loc="upper right", frameon=True, framealpha=0.92, fontsize=7)
    ax.grid(axis="y", color="#e8e8e8", linewidth=0.6)
    ax.set_axisbelow(True)


def _panel_exp3_breakdown(ax, data: dict):
    """Panel D: Exp3 band-status breakdown by model (stacked bars)."""
    summary = exp3_cal_summary(data)
    models = [m for m in ("M1b", "M3a", "M3b", "M3c", "M4b")]
    x = np.arange(len(models))
    bottom = np.zeros(len(models))
    series = (
        ("in_band", "#4c78a8", "in band"),
        ("low", "#d62728", "below band"),
        ("high", "#ff7f0e", "above band"),
    )
    for key, color, label in series:
        vals = np.array([summary["by_model"].get(m, {}).get(key, 0) for m in models])
        ax.bar(x, vals, bottom=bottom, color=color, label=label, width=0.62)
        for idx, val in enumerate(vals):
            if val > 0:
                ax.text(x[idx], bottom[idx] + val / 2.0, str(int(val)),
                        ha="center", va="center", fontsize=7.4, color="white")
        bottom += vals
    ax.set_xticks(x)
    ax.set_xticklabels(models)
    ax.set_ylim(0, 20)
    ax.set_ylabel("Number of records (18 per model)")
    ax.set_title("D. Exp3 band status by model (53 in band / 37 out)")
    ax.legend(loc="upper right", frameon=False, ncol=3, fontsize=7.2)
    ax.grid(axis="y", color="#e8e8e8", linewidth=0.6)
    ax.set_axisbelow(True)


def make_calibration_fpr(data: dict, out_dir: Path, plt) -> list:
    """Create calibration_fpr.{png,pdf}: four-panel independent FPR summary."""
    fig, axes = plt.subplots(2, 2, figsize=(14.6, 9.2))
    _panel_exp1a(axes[0, 0], data)
    _panel_exp2(axes[0, 1], data)
    _panel_exp3(axes[1, 0], data)
    _panel_exp3_breakdown(axes[1, 1], data)
    fig.suptitle(
        "Independent calibration/test FPR verification (target FPR=1%, validation band [0.0075, 0.0125] "
        "shaded); out-of-band points shown explicitly without retuning or reseeding",
        fontsize=11.8, y=0.985,
    )
    note = (
        "Thresholds are fitted only on independent calibration null cohorts (n=10000); test null "
        "cohorts (n=5000) are never used for threshold fitting. Exp1B rows (320) have calibration-only "
        "FPR (<=0.01) and no test-null evaluation; see exp1_calibration_fpr.csv. All 90 Exp3 protocol "
        "flags pass, but only 53/90 test FPRs are in band (31 below / 6 above; max 0.0142)."
    )
    fig.text(0.01, 0.045, note, fontsize=7.4, color="#333333", wrap=True)
    fig.text(0.01, 0.010, figure_footer(
        data["snapshot"],
        "sources: exp1_calibration_fpr.csv, exp2_calibration_fpr.csv, exp3_calibration_fpr.csv"
    ), fontsize=7.0, color="#555555")
    fig.subplots_adjust(left=0.06, right=0.985, top=0.90, bottom=0.145, hspace=0.34, wspace=0.18)
    return save_figure(fig, out_dir / "calibration_fpr")
