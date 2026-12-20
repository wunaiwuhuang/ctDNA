#!/usr/bin/env python3
# ============================================================================
# File     : exp1_figures.py
# Stage    : 06.exp1_benchmark (stage-local non-shared helper)
# Purpose  : Agg-rendered publication-style figures: Exp1A clean vs complex
#            LoD95 comparison with CI/status markers, Exp1B sensitivity
#            faceted heatmaps (K x input_ng for each model and UMI mode).
# Inputs   : Exp1A/Exp1B result rows, Exp1B scope, config snapshot, temp dir.
# Outputs  : exp1_lod95.png/pdf and exp1b_sensitivity.png/pdf (atomic).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp1_figures import plot_exp1_lod95, plot_exp1b_sensitivity
# Notes    : MPLCONFIGDIR must point inside project temp dir before import;
#            every figure carries generation date and config snapshot digest.
# ============================================================================

from __future__ import annotations

import math
import os
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.lines as mlines
import matplotlib.pyplot as plt
import numpy as np

from lib.callers import MODEL_IDS
from exp1_common import StageError

REGIME_STYLE = {
    "clean": {"color": "#1f77b4", "offset": -0.18, "label": "clean"},
    "complex": {"color": "#d95f02", "offset": 0.18, "label": "complex"},
}
STATUS_MARKER = {
    "ok": "o",
    "boundary_gt_max": "^",
    "boundary_lt_min": "v",
    "not_estimable": "x",
}
STATUS_LABEL = {
    "ok": "ok",
    "boundary_gt_max": "boundary_gt_max",
    "boundary_lt_min": "boundary_lt_min",
    "not_estimable": "not_estimable",
}
EXP1B_SUFFIX = {
    "ok": "",
    "boundary_gt_max": "+",
    "boundary_lt_min": "-",
    "not_estimable": "NE",
}


def snapshot_text(snapshot):
    """Format generation date and config snapshot digest line for figures."""
    return (
        "generated {date} | seed={seed} | pipeline md5 {pipe} | workflow md5 {wf} "
        "| paths md5 {paths}"
    ).format(
        date=snapshot["generated_date"],
        seed=snapshot["seed"],
        pipe=str(snapshot["pipeline_md5"])[:12],
        wf=str(snapshot["workflow_md5"])[:12],
        paths=str(snapshot["paths_md5"])[:12],
    )


def _save_figure_atomic(fig, targets, temp_dir):
    """Save a matplotlib figure to PNG/PDF targets atomically via temp_dir."""
    if not os.path.isdir(temp_dir):
        raise StageError("temp directory not found: {}".format(temp_dir))
    saved = []
    for target_path, fmt in targets:
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(
                prefix=".exp1_fig_", suffix="." + fmt, dir=temp_dir
            )
            os.close(fd)
            fig.savefig(tmp_path, format=fmt, bbox_inches="tight")
            os.replace(tmp_path, target_path)
            tmp_path = None
            saved.append(target_path)
        except OSError as exc:
            raise StageError("failed saving figure {}: {}".format(target_path, exc))
        finally:
            if tmp_path is not None and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
    plt.close(fig)
    return saved


def _plot_exp1a_regime(ax, rows_by_key, regime, snapshot):
    """Draw one regime's 8 model LoD95 points with CI and status markers."""
    style = REGIME_STYLE[regime]
    color = style["color"]
    for index, model_id in enumerate(MODEL_IDS):
        row = rows_by_key.get((regime, model_id))
        if row is None:
            continue
        x_value = index + style["offset"]
        lod = row["lod95_ppm"]
        status = row["lod95_status"]
        marker = STATUS_MARKER.get(status, "x")
        if lod is None:
            y_value = float(snapshot["lod_grid_primary_ppm"][0]) * 0.72
            ax.plot(x_value, y_value, marker="x", color=color, markersize=7)
            ax.annotate(
                "NE", (x_value, y_value), textcoords="offset points",
                xytext=(0, 6), ha="center", fontsize=6, color=color
            )
            continue
        y_value = float(lod)
        low = row["lod95_ci_low_ppm"]
        high = row["lod95_ci_high_ppm"]
        if low is not None and high is not None:
            ax.errorbar(
                x_value, y_value,
                yerr=[[max(0.0, y_value - float(low))],
                      [max(0.0, float(high) - y_value)]],
                fmt="none", ecolor=color, elinewidth=1.0, capsize=2.5,
                alpha=0.8, zorder=2
            )
        ax.plot(
            x_value, y_value, marker=marker, color=color, markersize=8,
            markerfacecolor=color if status == "ok" else "white",
            markeredgewidth=1.3, linestyle="none", zorder=3
        )
        ax.annotate(
            "{:.1f}".format(y_value), (x_value, y_value),
            textcoords="offset points", xytext=(0, 7), ha="center",
            fontsize=6.5, color="#222222"
        )


def plot_exp1_lod95(rows, png_path, pdf_path, snapshot, temp_dir):
    """Render Exp1A clean vs complex LoD95 comparison figure (PNG + PDF)."""
    rows_by_key = {
        (row["regime"], row["model"]): row for row in rows
    }
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    for regime in ("clean", "complex"):
        _plot_exp1a_regime(ax, rows_by_key, regime, snapshot)
    ax.set_yscale("log")
    grid = [float(v) for v in snapshot["lod_grid_primary_ppm"]]
    ax.set_ylim(min(grid) * 0.6, max(grid) * 2.4)
    ax.set_xticks(range(len(MODEL_IDS)))
    ax.set_xticklabels(list(MODEL_IDS))
    ax.set_ylabel("LoD95 (ppm, log scale)")
    ax.set_xlabel("Model")
    ax.set_title(
        "Exp1A LoD95: clean vs complex (tumor-informed, K=16, 30 ng, SSCS)"
    )
    ax.grid(axis="y", which="both", linestyle=":", linewidth=0.6, alpha=0.6)
    handles = [
        mlines.Line2D([], [], color=REGIME_STYLE[regime]["color"], marker="o",
                      linestyle="none", label=REGIME_STYLE[regime]["label"])
        for regime in ("clean", "complex")
    ]
    for status in ("ok", "boundary_gt_max", "boundary_lt_min", "not_estimable"):
        handles.append(
            mlines.Line2D(
                [], [], color="#333333", marker=STATUS_MARKER[status],
                markerfacecolor="white", linestyle="none",
                label=STATUS_LABEL[status]
            )
        )
    ax.legend(handles=handles, fontsize=7.5, ncol=2, loc="best", frameon=True)
    footer = snapshot_text(snapshot) + (
        " | target FPR={} band={}-{} | CI: {} bootstrap".format(
            snapshot["target_fpr"], snapshot["fpr_validation_band"][0],
            snapshot["fpr_validation_band"][1], snapshot["bootstrap_iters"]
        )
    )
    fig.text(0.5, 0.01, footer, ha="center", va="bottom", fontsize=7,
             color="#444444")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return _save_figure_atomic(
        fig, [(png_path, "png"), (pdf_path, "pdf")], temp_dir
    )


def _exp1b_matrix(rows_lookup, model_id, umi_mode, scope):
    """Build LoD and status matrices for one model/UMI panel."""
    k_grid = scope["K_grid"]
    ng_grid = scope["input_ng_grid"]
    lod_matrix = np.full((len(k_grid), len(ng_grid)), np.nan, dtype=np.float64)
    status_matrix = [["" for _ in ng_grid] for _ in k_grid]
    for i, k_value in enumerate(k_grid):
        for j, ng_value in enumerate(ng_grid):
            row = rows_lookup.get((model_id, umi_mode, int(k_value), float(ng_value)))
            if row is None:
                raise StageError(
                    "Exp1B missing condition model={} umi={} K={} ng={}".format(
                        model_id, umi_mode, k_value, ng_value
                    )
                )
            status_matrix[i][j] = row["lod95_status"]
            if row["lod95_ppm"] is not None:
                lod_matrix[i, j] = math.log10(float(row["lod95_ppm"]))
    return lod_matrix, status_matrix


def _draw_exp1b_panel(ax, rows_lookup, model_id, umi_mode, scope, vmin, vmax):
    """Draw one Exp1B heatmap panel with annotated LoD values/status."""
    k_grid = scope["K_grid"]
    ng_grid = scope["input_ng_grid"]
    lod_matrix, status_matrix = _exp1b_matrix(
        rows_lookup, model_id, umi_mode, scope
    )
    masked = np.ma.masked_invalid(lod_matrix)
    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#d9d9d9")
    image = ax.imshow(
        masked, origin="upper", aspect="auto", cmap=cmap, vmin=vmin, vmax=vmax
    )
    ax.set_xticks(range(len(ng_grid)))
    ax.set_xticklabels(["{:g}".format(v) for v in ng_grid], fontsize=6)
    ax.set_yticks(range(len(k_grid)))
    ax.set_yticklabels([str(v) for v in k_grid], fontsize=6)
    for i in range(len(k_grid)):
        for j in range(len(ng_grid)):
            status = status_matrix[i][j]
            suffix = EXP1B_SUFFIX.get(status, "?")
            if math.isnan(lod_matrix[i, j]):
                label = "NE"
                text_color = "#222222"
            else:
                label = "{:.0f}{}".format(10.0 ** lod_matrix[i, j], suffix)
                normalized = (lod_matrix[i, j] - vmin) / max(vmax - vmin, 1e-9)
                text_color = "white" if normalized < 0.55 else "black"
            ax.text(j, i, label, ha="center", va="center", fontsize=6,
                    color=text_color)
    ax.set_title("{} · {}".format(model_id, umi_mode), fontsize=8, pad=3)
    return image


def plot_exp1b_sensitivity(rows, scope, png_path, pdf_path, snapshot, temp_dir):
    """Render Exp1B faceted heatmaps for 8 models x UMI modes (PNG + PDF)."""
    rows_lookup = {
        (row["model"], row["umi_mode"], int(row["K"]), float(row["input_ng"])): row
        for row in rows
    }
    panels = [
        (model_id, umi_mode)
        for model_id in MODEL_IDS
        for umi_mode in scope["umi_modes"]
    ]
    n_panels = len(panels)
    n_cols = 4
    n_rows = int(math.ceil(float(n_panels) / float(n_cols)))
    fig, axes = plt.subplots(
        n_rows, n_cols, figsize=(15.0, 3.3 * n_rows), squeeze=False
    )
    grid = [float(v) for v in snapshot["lod_grid_primary_ppm"]]
    vmin = math.log10(min(grid))
    vmax = math.log10(max(grid))
    image = None
    for index, (model_id, umi_mode) in enumerate(panels):
        row_idx = index // n_cols
        col_idx = index % n_cols
        ax = axes[row_idx][col_idx]
        image = _draw_exp1b_panel(
            ax, rows_lookup, model_id, umi_mode, scope, vmin, vmax
        )
        if col_idx == 0:
            ax.set_ylabel("K", fontsize=7)
        if row_idx == n_rows - 1:
            ax.set_xlabel("input_ng", fontsize=7)
    for index in range(n_panels, n_rows * n_cols):
        axes[index // n_cols][index % n_cols].axis("off")
    if image is not None:
        colorbar_axes = fig.add_axes([0.92, 0.24, 0.012, 0.52])
        cbar = fig.colorbar(image, cax=colorbar_axes)
        cbar.set_label("log10(LoD95 ppm)", fontsize=7)
        cbar.ax.tick_params(labelsize=6)
    fig.suptitle(
        "Exp1B sensitivity (clean tumor-informed, wbc_depth=0, kappa=None): "
        "8 models x K x input_ng x UMI",
        fontsize=11, y=0.995
    )
    footer = snapshot_text(snapshot) + (
        " | +: boundary_gt_max; -: boundary_lt_min; NE: not_estimable"
    )
    fig.text(0.5, 0.005, footer, ha="center", va="bottom", fontsize=7,
             color="#444444")
    fig.subplots_adjust(left=0.05, right=0.90, top=0.95, bottom=0.055,
                        hspace=0.38, wspace=0.12)
    return _save_figure_atomic(
        fig, [(png_path, "png"), (pdf_path, "pdf")], temp_dir
    )
