#!/usr/bin/env python3
# File     : exp3_plots.py
# Stage    : 08.exp3_fn_attribution (01.src/script/08.exp3_fn_attribution/)
# Purpose  : Render publication-style Exp3 dual-source phase diagram and
#            all-model TF* vs K panels as PNG/PDF with date/config labels.
# Inputs   : Main attribution rows, TF* rows, spec, config and generated_at.
# Outputs  : exp3_fn_phase.png/pdf and exp3_tf_star.png/pdf under stage08.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : from exp3_plots import make_figures
# Notes    : Uses matplotlib Agg backend (MPLCONFIGDIR set by wrapper caller);
#            English labels avoid font dependency.
# ============================================================================

from __future__ import annotations

import os
import textwrap

import numpy as np


def _phase_label(row):
    """Return safe float share for plotting, or NaN when undefined."""
    value = row.get("share_phys")
    return np.nan if value is None else float(value)


def _phase_algo(row):
    """Return safe float algo share for plotting, or NaN when undefined."""
    value = row.get("share_algo")
    return np.nan if value is None else float(value)


def _phase_axes_data(main_rows, tf_rows, spec):
    """Index primary-model phase shares by (K, UMI) and TF* rows by group."""
    primary = spec["primary_model"]
    by_ku = {}
    for row in main_rows:
        if row["model"] != primary:
            continue
        key = (int(row["K"]), row["umi_mode"])
        by_ku.setdefault(key, []).append(row)
    tf_map = {
        (int(row["K"]), row["umi_mode"], row["model"]): row for row in tf_rows
    }
    return by_ku, tf_map


def _draw_phase_facet(ax, umi, K, row_index, col_index, umis, selected,
                      result, grid_tf):
    """Draw one K/UMI facet with share curves, 0.5 line and TF* annotation."""
    xs = [float(item["tf_ppm"]) for item in selected]
    phys = [_phase_label(item) for item in selected]
    algo = [_phase_algo(item) for item in selected]
    ax.plot(xs, phys, marker="o", markersize=3, linewidth=1.3,
            color="#1f77b4", label="Share_phys")
    ax.plot(xs, algo, marker="s", markersize=3, linewidth=1.1,
            linestyle="--", color="#d62728", label="Share_algo")
    ax.axhline(0.5, color="0.5", linestyle=":", linewidth=0.8)
    ax.set_xscale("log")
    ax.set_xticks(grid_tf)
    ax.set_xticklabels([str(int(value)) if float(value).is_integer()
                         else str(value) for value in grid_tf],
                        fontsize=6, rotation=45)
    ax.minorticks_off()
    ax.set_ylim(-0.04, 1.04)
    if xs:
        ax.set_xlim(min(xs) * 0.85, max(xs) * 1.15)
    if row_index == 0:
        ax.set_title("K = {}".format(K), fontsize=10)
    if col_index == 0:
        ax.set_ylabel("{}\nFN share".format(umi))
    if row_index == len(umis) - 1:
        ax.set_xlabel("TF (ppm)")
    if result is not None:
        if result["tf_star_status"] == "ok" and result["tf_star_ppm"] is not None:
            value = float(result["tf_star_ppm"])
            ax.axvline(value, color="black", linestyle="--", linewidth=0.8)
            ax.scatter([value], [0.5], marker="*", s=80, color="black", zorder=5)
            tag = "TF*={:.2f} ppm".format(value)
        else:
            tag = "TF*: {}".format(result["tf_star_status"])
        ax.text(0.03, 0.04, tag, transform=ax.transAxes, fontsize=7,
                va="bottom", ha="left",
                bbox=dict(boxstyle="round,pad=0.2", fc="white",
                          ec="0.8", alpha=0.85))
    ax.grid(True, alpha=0.25)


def make_phase_figure(output_dir, main_rows, tf_rows, spec, config, generated_at):
    """Create exp3_fn_phase.png/pdf: dual-source shares by K and UMI (M3a)."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    primary = spec["primary_model"]
    grid_tf = [float(value) for value in spec["tf_ppm_grid"]]
    by_ku, tf_map = _phase_axes_data(main_rows, tf_rows, spec)
    umis = list(spec["umi_modes"])
    ks = list(spec["K_grid"])
    fig, axes = plt.subplots(
        len(umis), len(ks), figsize=(3.25 * len(ks), 3.1 * len(umis) + 1.3),
        squeeze=False, sharex=True, sharey=True,
    )
    for row_index, umi in enumerate(umis):
        for col_index, K in enumerate(ks):
            selected = sorted(
                by_ku.get((int(K), umi), []),
                key=lambda item: float(item["tf_ppm"]),
            )
            _draw_phase_facet(
                axes[row_index][col_index], umi, K, row_index, col_index,
                umis, selected, tf_map.get((int(K), umi, primary)), grid_tf,
            )
    handles, labels = axes[0][0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="upper center", ncol=2,
                   bbox_to_anchor=(0.5, 0.935), frameon=False)
    title = (
        "Exp3 FN dual-source phase diagram (primary model {}; share_algo=1-share_phys)\n"
        "clean tumor-informed, wbc_depth=0, input={} ng, n={} per TF point; "
        "generated {}; pipeline={} workflow={}"
    ).format(
        primary, spec["scenario"]["main_input_ng"], spec["n_eval_per_grid"],
        generated_at[:10], config["pipeline_md5"][:12],
        config["workflow_md5"][:12],
    )
    fig.suptitle(title, fontsize=10.5, y=0.995)
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.90))
    png_path = os.path.join(output_dir, "exp3_fn_phase.png")
    pdf_path = os.path.join(output_dir, "exp3_fn_phase.pdf")
    fig.savefig(png_path, dpi=200, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return ["exp3_fn_phase.png", "exp3_fn_phase.pdf"]


def _tf_star_panel(ax, tf_rows, spec, umi, models, colors):
    """Draw one UMI TF* vs K panel and return number of in-range groups."""
    ks = [int(value) for value in spec["K_grid"]]
    non_ok = {}
    n_ok = 0
    for model in models:
        by_k = {
            int(row["K"]): row for row in tf_rows
            if row["umi_mode"] == umi and row["model"] == model
        }
        xs = []
        ys = []
        for K in ks:
            row = by_k.get(K)
            if row is None:
                continue
            if row["tf_star_status"] == "ok" and row["tf_star_ppm"] is not None:
                xs.append(K)
                ys.append(float(row["tf_star_ppm"]))
                n_ok += 1
            else:
                non_ok.setdefault(model, []).append(
                    "K{}:{}".format(K, row["tf_star_status"])
                )
        label = "{} ({} ok)".format(model, len(xs))
        if xs:
            ax.plot(xs, ys, marker="o", markersize=4, linewidth=1.3,
                    color=colors[model], label=label)
        else:
            ax.plot([], [], label=label)
    ax.set_xscale("log")
    ax.set_xticks(ks)
    ax.set_xticklabels([str(K) for K in ks])
    ax.minorticks_off()
    if n_ok > 0:
        ax.set_yscale("log")
    ax.set_xlabel("K (tracking loci)")
    ax.set_ylabel("TF* (ppm) where Share_phys = 0.5")
    ax.set_title("{} (in-range groups: {}/{})".format(
        umi, n_ok, len(models) * len(ks)
    ))
    ax.grid(True, alpha=0.25)
    ax.legend(fontsize=7, loc="best")
    if non_ok:
        parts = [
            "{}: {}".format(model, ", ".join(items))
            for model, items in sorted(non_ok.items())
        ]
        note = textwrap.fill("Not in range: " + "; ".join(parts), width=58)
        ax.text(0.02, 0.02, note, transform=ax.transAxes, fontsize=5.8,
                va="bottom", ha="left",
                bbox=dict(boxstyle="round,pad=0.25", fc="white",
                          ec="0.8", alpha=0.85))
    return n_ok


def make_tf_star_figure(output_dir, tf_rows, spec, config, generated_at):
    """Create exp3_tf_star.png/pdf: TF* vs K per model and UMI panel."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    umis = list(spec["umi_modes"])
    models = list(spec["models"])
    palette = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
               "#8c564b", "#17becf"]
    colors = {model: palette[index % len(palette)]
              for index, model in enumerate(models)}
    fig, axes = plt.subplots(1, len(umis), figsize=(6.4 * len(umis), 4.9),
                             squeeze=False)
    for index, umi in enumerate(umis):
        _tf_star_panel(axes[0][index], tf_rows, spec, umi, models, colors)
    title = (
        "Exp3 TF* phase boundary by K, UMI and model (log10-TF interpolation)\n"
        "clean tumor-informed, wbc_depth=0, input={} ng, n={} per TF point; "
        "generated {}; pipeline={} workflow={}"
    ).format(
        spec["scenario"]["main_input_ng"], spec["n_eval_per_grid"],
        generated_at[:10], config["pipeline_md5"][:12],
        config["workflow_md5"][:12],
    )
    fig.suptitle(title, fontsize=10.5)
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.92))
    png_path = os.path.join(output_dir, "exp3_tf_star.png")
    pdf_path = os.path.join(output_dir, "exp3_tf_star.pdf")
    fig.savefig(png_path, dpi=200, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return ["exp3_tf_star.png", "exp3_tf_star.pdf"]


def make_figures(output_dir, main_rows, tf_rows, spec, config, generated_at):
    """Render both Exp3 figures and return their basenames in fixed order."""
    phase = make_phase_figure(
        output_dir, main_rows, tf_rows, spec, config, generated_at
    )
    tf_star = make_tf_star_figure(
        output_dir, tf_rows, spec, config, generated_at
    )
    return list(phase) + list(tf_star)


