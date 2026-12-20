#!/usr/bin/env python3
# ============================================================================
# File     : exp2_plots.py
# Stage    : 07.exp2_chip_filter (stage-local helper)
# Purpose  : Render the Exp2 six-panel comparison figure (sensitivity,
#            specificity/FPR, Youden, uncalibrated FPR impact, recalibrated
#            LoD95 and group-stratified delta sensitivity vs S0) to PNG/PDF.
# Inputs   : Exp2 main rows, calibration rows, config (for md5/date title).
# Outputs  : exp2_chip_benefit.png and exp2_chip_benefit.pdf (atomic save).
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : save_exp2_figure(config, main_rows, calibration_rows, png, pdf, temp)
# Notes    : Uses matplotlib Agg backend; date and pipeline md5 are embedded
#            in the figure suptitle for provenance.
# ============================================================================

from __future__ import annotations

import datetime
import os

import matplotlib

matplotlib.use("Agg")
import numpy as np
import matplotlib.pyplot as plt

from exp2_common import GENE_GROUP_ORDER, GROUPS_3, Exp2Error

STRATEGY_SHORT = {
    "S0_none": "S0\nnone",
    "S1a_myeloid_blacklist": "S1a\nmyeloid",
    "S1b_aggressive_blacklist": "S1b\naggressive",
    "S2_wbc_300x": "S2\nWBC 300x",
    "S3_wbc_3000x": "S3\nWBC 3000x",
}
COLORS = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B3", "#937860"]
GROUP_COLORS = {
    "myeloid_chip": "#4C72B0",
    "chip_driver_overlap": "#DD8452",
    "lung_specific": "#55A868",
    "all": "#8172B3",
}


def _index_main(rows):
    """Index main rows by (strategy, rounded tf, gene_group)."""
    index = {}
    for row in rows:
        key = (
            row["strategy"],
            round(float(row["tf"]), 9),
            row["gene_group"],
        )
        index[key] = row
    return index


def _short_labels(strategies):
    """Return short two-line x-axis labels for strategies."""
    out = []
    for name in strategies:
        out.append(STRATEGY_SHORT.get(name, name))
    return out


def _annotate_bars(ax, bars, fmt="{:.3f}"):
    """Annotate each bar with its value above/below the bar."""
    for bar in bars:
        height = bar.get_height()
        va = "bottom" if height >= 0 else "top"
        offset = 0.01 if height >= 0 else -0.01
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            height + offset,
            fmt.format(height),
            ha="center",
            va=va,
            fontsize=6.5,
        )


def _panel_sensitivity(ax, strategies, tf_values, index):
    """Plot overall sensitivity by strategy and TF."""
    x = np.arange(len(strategies))
    width = 0.36
    for idx, tf in enumerate(tf_values):
        values = [
            index[(name, round(float(tf), 9), "all")]["sensitivity"]
            for name in strategies
        ]
        offset = (idx - 0.5) * width
        bars = ax.bar(
            x + offset, values, width, label="TF={:.1f}%".format(tf * 100.0),
            color=COLORS[idx],
        )
        _annotate_bars(ax, bars, "{:.3f}")
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    ax.set_ylim(0.0, 1.15)
    ax.set_ylabel("Sensitivity (all Panel)")
    ax.set_title("A. Sensitivity at TF 0.2% / 0.4% (all)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=7)


def _panel_specificity(ax, strategies, calibration_rows):
    """Plot overall recalibrated specificity (with saved test FPR)."""
    lookup = {row["strategy"]: row for row in calibration_rows}
    values = [1.0 - float(lookup[name]["test_fpr_chip"]) for name in strategies]
    x = np.arange(len(strategies))
    bars = ax.bar(x, values, 0.62, color=COLORS[3], label="Specificity")
    _annotate_bars(ax, bars, "{:.4f}")
    for pos, name in enumerate(strategies):
        row = lookup[name]
        ax.text(
            pos, 0.972,
            "FPR={:.4f}\nin_band={}".format(
                float(row["test_fpr_chip"]), bool(row["test_in_band"])
            ),
            ha="center", va="bottom", fontsize=6.5,
        )
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    low = min(values)
    ax.set_ylim(min(0.97, low - 0.008), 1.002)
    ax.axhline(0.99, color="gray", linestyle="--", linewidth=0.8,
               label="1 - target FPR (0.99)")
    ax.set_ylabel("Specificity (all, recalibrated)")
    ax.set_title("B. Specificity at 1% target FPR (all)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=6.5, loc="lower right")


def _panel_youden(ax, strategies, tf_values, index):
    """Plot overall Youden index by strategy and TF."""
    x = np.arange(len(strategies))
    width = 0.36
    for idx, tf in enumerate(tf_values):
        values = [
            index[(name, round(float(tf), 9), "all")]["youden"]
            for name in strategies
        ]
        offset = (idx - 0.5) * width
        bars = ax.bar(
            x + offset, values, width, label="TF={:.1f}%".format(tf * 100.0),
            color=COLORS[idx],
        )
        _annotate_bars(ax, bars, "{:.3f}")
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    ax.axhline(0.0, color="black", linewidth=0.7)
    ax.set_ylabel("Youden = sens + spec - 1")
    ax.set_title("C. Youden index (all)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=7)


def _panel_uncalibrated_fpr(ax, strategies, calibration_rows):
    """Plot uncalibrated vs recalibrated overall test FPR."""
    lookup = {row["strategy"]: row for row in calibration_rows}
    x = np.arange(len(strategies))
    width = 0.36
    recal = [float(lookup[name]["test_fpr_chip"]) for name in strategies]
    uncal = [float(lookup[name]["uncalibrated_fpr"]) for name in strategies]
    bars1 = ax.bar(x - width / 2.0, recal, width,
                   label="Recalibrated (with CHIP cal)", color=COLORS[0])
    bars2 = ax.bar(x + width / 2.0, uncal, width,
                   label="Uncalibrated (no-CHIP cal)", color=COLORS[1])
    _annotate_bars(ax, bars1, "{:.4f}")
    _annotate_bars(ax, bars2, "{:.4f}")
    ax.axhline(0.01, color="gray", linestyle="--", linewidth=0.8,
               label="Target FPR 1%")
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    ax.set_ylabel("Test FPR (all, n=5000)")
    ax.set_title("D. Uncalibrated specificity impact (all)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=6.5)


def _panel_lod95(ax, strategies, groups, index, tf_ref):
    """Plot recalibrated LoD95 by strategy and gene_group."""
    x = np.arange(len(strategies))
    width = 0.8 / float(len(groups))
    for g_idx, group in enumerate(groups):
        values = []
        statuses = []
        for name in strategies:
            row = index[(name, round(float(tf_ref), 9), group)]
            value = row["recalibrated_lod95_ppm"]
            values.append(float(value) if value not in (None, "") else 0.0)
            statuses.append(row["recalibrated_lod95_status"])
        offset = (g_idx - (len(groups) - 1) / 2.0) * width
        bars = ax.bar(
            x + offset, values, width, label=group,
            color=GROUP_COLORS.get(group, COLORS[g_idx % len(COLORS)]),
        )
        for pos, bar in enumerate(bars):
            status = statuses[pos]
            label = "{:.0f}".format(bar.get_height()) if bar.get_height() > 0 else "NA"
            if status != "ok":
                label = label + "*"
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + max(values) * 0.01,
                label, ha="center", va="bottom", fontsize=5.8,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    ax.set_ylabel("Recalibrated LoD95 (ppm)")
    ax.set_title("E. Recalibrated LoD95 (M3a) by strategy x group\n* status != ok")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=6.5, ncol=2)


def _panel_delta_group(ax, strategies, groups, index, tf_ref):
    """Plot delta sensitivity vs S0 by strategy and gene_group at TF 0.2%."""
    x = np.arange(len(strategies))
    width = 0.8 / float(len(groups))
    for g_idx, group in enumerate(groups):
        values = [
            index[(name, round(float(tf_ref), 9), group)][
                "delta_sensitivity_vs_S0"
            ]
            for name in strategies
        ]
        offset = (g_idx - (len(groups) - 1) / 2.0) * width
        bars = ax.bar(
            x + offset, values, width, label=group,
            color=GROUP_COLORS.get(group, COLORS[g_idx % len(COLORS)]),
        )
        _annotate_bars(ax, bars, "{:+.3f}")
    ax.set_xticks(x)
    ax.set_xticklabels(_short_labels(strategies), fontsize=7.5)
    ax.axhline(0.0, color="black", linewidth=0.7)
    ax.set_ylabel("Delta sensitivity vs S0")
    ax.set_title("F. Delta sensitivity vs S0 at TF 0.2% (by gene_group)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(fontsize=6.5, ncol=2)


def _savefig_atomic(fig, output_png, output_pdf, temp_dir):
    """Save figure to temp PNG/PDF in temp_dir then replace final files."""
    tmp_png = os.path.join(temp_dir, ".exp2_tmp_figure.png")
    tmp_pdf = os.path.join(temp_dir, ".exp2_tmp_figure.pdf")
    try:
        fig.savefig(tmp_png, format="png", dpi=150, bbox_inches="tight")
        fig.savefig(tmp_pdf, format="pdf", bbox_inches="tight")
        os.replace(tmp_png, output_png)
        os.replace(tmp_pdf, output_pdf)
    except OSError as exc:
        raise Exp2Error("failed to save Exp2 figures: {}".format(exc))
    finally:
        for path in (tmp_png, tmp_pdf):
            if os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass


def save_exp2_figure(config, main_rows, calibration_rows, output_png,
                     output_pdf, temp_dir):
    """Render the six-panel Exp2 comparison figure to PNG and PDF."""
    strategies = list(config["strategy_map"].keys())
    if [item["strategy"] for item in config["strategy_defs"]] != strategies:
        strategies = [item["strategy"] for item in config["strategy_defs"]]
    tf_values = [float(value) for value in config["tf_grid"]]
    groups = list(GENE_GROUP_ORDER)
    index = _index_main(main_rows)
    fig, axes = plt.subplots(2, 3, figsize=(17.5, 10.5), dpi=150)
    _panel_sensitivity(axes[0, 0], strategies, tf_values, index)
    _panel_specificity(axes[0, 1], strategies, calibration_rows)
    _panel_youden(axes[0, 2], strategies, tf_values, index)
    _panel_uncalibrated_fpr(axes[1, 0], strategies, calibration_rows)
    _panel_lod95(axes[1, 1], strategies, groups, index, tf_values[0])
    _panel_delta_group(axes[1, 2], strategies, groups, index, tf_values[0])
    generated = datetime.date.today().isoformat()
    title = (
        "ctDNA Toolbench Exp2 | fixed_panel K=50 | reader=M3a | clean SSCS | "
        "target FPR=1% | generated={date}\n"
        "config: pipeline.yaml md5={pmd5} | workflow md5={wmd5}"
    ).format(
        date=generated,
        pmd5=config["pipeline_md5"],
        wmd5=config["workflow_md5"],
    )
    fig.suptitle(title, fontsize=10.5, y=0.995)
    fig.tight_layout(rect=[0.0, 0.0, 1.0, 0.955])
    _savefig_atomic(fig, output_png, output_pdf, temp_dir)
    plt.close(fig)
