#!/usr/bin/env python3
# ============================================================================
# File     : 01.extract_priors.py
# Stage    : 01.priors (01.src/script/01.priors/)
# Purpose  : Clean the five registered studies and extract all scientific
#            priors into 05.results/01.priors/priors.json.
# Inputs   : $PROJECT_ROOT, $RUN, paths_*.yaml, pipeline.yaml,
#            rawdata_inventory.json and 04.RAWDATA/ tables (read-only).
# Outputs  : 05.results/01.priors/priors.json and $RUN/artifacts.txt.
# Host     : hku-sbms-spgpu (single host; no absolute paths hardcoded)
# Usage    : bash 01.src/script/lib/run_wrapper.sh 01.priors 01.extract_priors.py
# Notes    : Python 3.6.8 compatible; values are computed from source files.
# ============================================================================

from __future__ import print_function

import json
import os
import sys

sys.dont_write_bytecode = True

from lib.priors_common import (
    DIRECT_12_KEYS,
    EXCLUSION_KEYS,
    PYRIMIDINE_6_KEYS,
    PriorsError,
    iso_utc_now,
    load_config,
    project_path,
    relative_posix,
    require_env_dir,
    resolve_project_dirs,
)
from lib.priors_stats import atomic_write_json, find_nonfinite, write_artifacts
from lib.priors_summary import (
    TCGA_DEFINITION,
    TRACERX_DEFINITION,
    build_k_avail,
    build_spectrum_outputs,
    compute_cfdna_input,
)
from lib.priors_tissue import (
    LUAD_ID,
    LUSC_ID,
    TISSUE_STUDIES,
    TRACERX_ID,
    analyse_tcga,
    analyse_tracerx,
)
from lib.priors_clonal import compute_clonal_fraction
from lib.priors_chip import CFDNA_STUDY_ID, build_chip_vaf
from lib.priors_chip_genes import MSK_CH_STUDY_ID, build_chip_gene_weights
from lib.priors_notes import build_method_notes, build_notes

STUDY_IDS = (TRACERX_ID, LUAD_ID, LUSC_ID, CFDNA_STUDY_ID, MSK_CH_STUDY_ID)
EXPECTED_STUDY_FILES = {
    TRACERX_ID: (
        "data_mutations.txt",
        "data_clinical_sample.txt",
        "data_clinical_patient.txt",
    ),
    LUAD_ID: ("data_mutations.txt", "data_clinical_sample.txt"),
    LUSC_ID: ("data_mutations.txt", "data_clinical_sample.txt"),
    CFDNA_STUDY_ID: ("data_mutations.txt", "data_clinical_sample.txt"),
    MSK_CH_STUDY_ID: ("data_mutations.txt", "data_clinical_sample.txt"),
}


def _load_inventory(project_root, paths_info):
    """Load rawdata_inventory.json from the stage 00 results directory."""
    inv_rel = os.path.join(paths_info["stage00_rel"], "rawdata_inventory.json")
    inv_path = project_path(project_root, inv_rel)
    if not os.path.isfile(inv_path):
        raise PriorsError("rawdata inventory not found: {}".format(inv_rel))
    try:
        with open(inv_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise PriorsError("failed to read rawdata inventory: {}".format(exc))
    if not isinstance(data, dict) or not isinstance(data.get("studies"), list):
        raise PriorsError("rawdata inventory lacks studies list")
    return data


def _resolve_inputs(project_root, paths_info, inventory):
    """Resolve and verify inventory-registered input files for the five studies."""
    studies = {}
    for study in inventory["studies"]:
        if not isinstance(study, dict) or not isinstance(study.get("study_id"), str):
            raise PriorsError("inventory contains an invalid study entry")
        study_id = study["study_id"]
        if study_id in studies:
            raise PriorsError("duplicate inventory study: {}".format(study_id))
        studies[study_id] = study
    if len(studies) != len(STUDY_IDS) or set(studies.keys()) != set(STUDY_IDS):
        raise PriorsError("inventory study set does not match the five expected studies")
    rawdata_rel = paths_info["rawdata_rel"].rstrip("/")
    inputs = {}
    for study_id in STUDY_IDS:
        study = studies[study_id]
        if not isinstance(study.get("url"), str) or not study["url"]:
            raise PriorsError("{} inventory entry lacks url".format(study_id))
        local_dir = study.get("local_dir")
        if not isinstance(local_dir, str) or not local_dir:
            raise PriorsError("{} inventory entry lacks local_dir".format(study_id))
        project_path(project_root, local_dir)
        if local_dir.rstrip("/") != rawdata_rel and not local_dir.startswith(
            rawdata_rel + "/"
        ):
            raise PriorsError("{} local_dir is outside rawdata dir".format(study_id))
        inventory_files = {}
        for entry in study.get("files", []):
            if isinstance(entry, dict) and isinstance(entry.get("basename"), str):
                inventory_files[entry["basename"]] = entry
        resolved_files = {}
        for basename in EXPECTED_STUDY_FILES[study_id]:
            entry = inventory_files.get(basename)
            if entry is None:
                raise PriorsError("inventory missing {}/{}".format(study_id, basename))
            expected_rel = os.path.join(local_dir, basename)
            if entry.get("path") != expected_rel:
                raise PriorsError(
                    "inventory path mismatch for {}/{}".format(study_id, basename)
                )
            if entry.get("md5") is None or entry.get("rows") is None:
                raise PriorsError(
                    "inventory md5/rows missing for {}/{}".format(study_id, basename)
                )
            abs_path = project_path(project_root, entry["path"])
            if not os.path.isfile(abs_path):
                raise PriorsError(
                    "registered input file missing: {}".format(entry["path"])
                )
            if entry.get("bytes") is not None and os.path.getsize(abs_path) != int(entry["bytes"]):
                raise PriorsError(
                    "registered input size mismatch: {}".format(entry["path"])
                )
            resolved_files[basename] = {"abs": abs_path, "entry": entry}
        inputs[study_id] = {"study": study, "files": resolved_files}
    return inputs


def _build_sources(inputs):
    """Build the sources[] list from actually-read inventory files."""
    sources = []
    for study_id in STUDY_IDS:
        study = inputs[study_id]["study"]
        files = []
        for basename in EXPECTED_STUDY_FILES[study_id]:
            entry = inputs[study_id]["files"][basename]["entry"]
            files.append({
                "name": basename,
                "md5": entry["md5"],
                "rows": entry["rows"],
                "bytes": entry.get("bytes"),
                "path": entry["path"],
            })
        sources.append({
            "study_id": study_id,
            "url": study["url"],
            "local_dir": study.get("local_dir"),
            "retained": True,
            "files": files,
        })
    return sources


def _combine_spectrum_counts(study_records, field):
    """Sum per-study spectrum counts with deterministic key ordering."""
    keys = PYRIMIDINE_6_KEYS if field == "spec6" else DIRECT_12_KEYS
    combined = {key: 0 for key in keys}
    for study_id in TISSUE_STUDIES:
        counts = study_records[study_id][field]
        for key in keys:
            combined[key] += int(counts.get(key, 0))
    return combined


def _study_spectrum_inputs(results):
    """Build spectrum input payloads with study definitions."""
    return {
        TRACERX_ID: {
            "spec6": results[TRACERX_ID]["spec6"],
            "spec12": results[TRACERX_ID]["spec12"],
            "n_kept": results[TRACERX_ID]["n_kept"],
            "definition": TRACERX_DEFINITION,
        },
        LUAD_ID: {
            "spec6": results[LUAD_ID]["spec6"],
            "spec12": results[LUAD_ID]["spec12"],
            "n_kept": results[LUAD_ID]["n_kept"],
            "definition": TCGA_DEFINITION.format(study=LUAD_ID),
        },
        LUSC_ID: {
            "spec6": results[LUSC_ID]["spec6"],
            "spec12": results[LUSC_ID]["spec12"],
            "n_kept": results[LUSC_ID]["n_kept"],
            "definition": TCGA_DEFINITION.format(study=LUSC_ID),
        },
    }


def _build_filter_audit(tissue_results, chip_result, genes_result):
    """Assemble top-level filter_audit with cleaning rules and per-study counts."""
    return {
        "cleaning_rules": {
            "tissue_snv_filter": (
                "Variant_Type == 'SNP'; Reference_Allele and Tumor_Seq_Allele2 "
                "single A/C/G/T with ref != alt; parseable finite numeric "
                "t_alt_count and t_ref_count; t_alt_count >= 5; t_alt_count + "
                "t_ref_count >= 30; VAF = t_alt_count/(t_alt_count + t_ref_count) "
                ">= 0.05. Rows with parseable numeric t_alt_count < 0 or "
                "t_ref_count < 0 are anomalous and excluded in "
                "exclusions.negative_counts (never retained; "
                "negative_count_rows_retained and vaf_gt_1_rows_retained remain 0). "
                "FILTER column is not used for exclusion; non-PASS kept rows are "
                "counted for audit only."
            ),
            "tracerx_ctdna_exclusion": (
                "Rows whose Tumor_Sample_Barcode contains 'ctdna' (case-insensitive) "
                "are excluded before tissue spectrum/k_avail/clonal calculations; "
                "tissue spectrum uses non-ctDNA R + LN samples; k_avail and clonal "
                "sharing use primary -R\\d+$ samples only."
            ),
            "chip_vaf_cfdna_filter": (
                "Single-base SNP (Variant_Type == 'SNP', ref/alt single A/C/G/T, "
                "ref != alt); parseable t_alt_count >= 5 and t_alt_count + "
                "t_ref_count >= 30; negative counts excluded in "
                "exclusions.negative_counts; no tissue VAF >= 0.05 threshold. "
                "Paired tumor variants use the same filter; not_in_tumor = cfDNA key "
                "absent from same-patient paired tumor key set (CHIP-enrichment "
                "proxy; cfdna_msk_2019 has no WBC variant labels)."
            ),
            "msk_ch_snp_filter": (
                "Single-base SNP (Variant_Type == 'SNP', ref/alt single A/C/G/T, "
                "ref != alt); no count/VAF filter because t_alt_count/t_ref_count "
                "are empty and no VAF column exists; all single-base SNPs retained."
            ),
        },
        "exclusion_order": list(EXCLUSION_KEYS),
        "studies": {
            TRACERX_ID: tissue_results[TRACERX_ID]["audit"],
            LUAD_ID: tissue_results[LUAD_ID]["audit"],
            LUSC_ID: tissue_results[LUSC_ID]["audit"],
            CFDNA_STUDY_ID: chip_result["filter_audit"],
            MSK_CH_STUDY_ID: genes_result["filter_audit"],
        },
    }


def _extract_payload(project_root, paths_info, pipeline, inputs):
    """Compute the complete priors payload from the five registered studies."""
    tr_files = inputs[TRACERX_ID]["files"]
    luad_files = inputs[LUAD_ID]["files"]
    lusc_files = inputs[LUSC_ID]["files"]
    tr_result = analyse_tracerx(
        tr_files["data_mutations.txt"]["abs"],
        tr_files["data_clinical_sample.txt"]["abs"],
        tr_files["data_clinical_patient.txt"]["abs"],
    )
    luad_result = analyse_tcga(
        LUAD_ID, luad_files["data_mutations.txt"]["abs"],
        luad_files["data_clinical_sample.txt"]["abs"],
    )
    lusc_result = analyse_tcga(
        LUSC_ID, lusc_files["data_mutations.txt"]["abs"],
        lusc_files["data_clinical_sample.txt"]["abs"],
    )
    tissue_results = {
        TRACERX_ID: tr_result, LUAD_ID: luad_result, LUSC_ID: lusc_result
    }
    simulator = pipeline.get("simulator")
    chip_cfg = pipeline.get("chip")
    if not isinstance(simulator, dict) or not isinstance(chip_cfg, dict):
        raise PriorsError("pipeline.yaml lacks simulator/chip mappings")
    clonal = compute_clonal_fraction(
        tr_result["clonal_records"], tr_result["regions_by_patient"],
        tr_result["patient_universe"], simulator.get("clonality"),
    )
    k_avail = build_k_avail({
        TRACERX_ID: tr_result["k_counts"],
        LUAD_ID: luad_result["k_counts"],
        LUSC_ID: lusc_result["k_counts"],
    })
    study_spectrum = _study_spectrum_inputs(tissue_results)
    spectrum = build_spectrum_outputs(
        _combine_spectrum_counts(tissue_results, "spec6"),
        _combine_spectrum_counts(tissue_results, "spec12"),
        study_spectrum,
    )
    cfdna_input = compute_cfdna_input(
        tr_files["data_clinical_patient.txt"]["abs"],
        tr_files["data_clinical_patient.txt"]["entry"]["path"],
        simulator.get("default_input_ng"),
    )
    chip_result = build_chip_vaf(
        inputs[CFDNA_STUDY_ID]["files"]["data_mutations.txt"]["abs"],
        inputs[CFDNA_STUDY_ID]["files"]["data_clinical_sample.txt"]["abs"],
        chip_cfg,
    )
    genes_result = build_chip_gene_weights(
        inputs[MSK_CH_STUDY_ID]["files"]["data_mutations.txt"]["abs"],
        inputs[MSK_CH_STUDY_ID]["files"]["data_clinical_sample.txt"]["abs"],
    )
    filter_audit = _build_filter_audit(tissue_results, chip_result, genes_result)
    priors = {
        "schema_version": "1.0",
        "generated_at": iso_utc_now(),
        "sources": _build_sources(inputs),
        "mutation_spectrum_6": spectrum["mutation_spectrum_6"],
        "mutation_spectrum_6_counts": spectrum["mutation_spectrum_6_counts"],
        "mutation_spectrum_12": spectrum["mutation_spectrum_12"],
        "mutation_spectrum_by_study": spectrum["mutation_spectrum_by_study"],
        "k_avail": k_avail,
        "clonal_fraction": clonal,
        "chip_vaf": chip_result["chip_vaf"],
        "chip_gene_weights": genes_result["chip_gene_weights"],
        "cfdna_input_ng": cfdna_input,
        "filter_audit": filter_audit,
        "method_notes": build_method_notes(),
        "notes": [],
    }
    priors["notes"] = build_notes(priors, pipeline)
    bad = find_nonfinite(priors)
    if bad:
        raise PriorsError("non-finite values in priors payload: {}".format(", ".join(bad[:5])))
    return priors


def _log_summary(priors):
    """Print a concise summary of computed priors to the run log."""
    spec = priors["mutation_spectrum_6"]
    k_avail = priors["k_avail"]
    clonal = priors["clonal_fraction"]["empirical_checks"]
    chip = priors["chip_vaf"]
    genes = priors["chip_gene_weights"]
    cfdna = priors["cfdna_input_ng"]
    top5 = ", ".join(
        "{}={}".format(item["gene"], item["count"]) for item in genes["top_15"][:5]
    )
    print("priors.json extraction summary")
    print("spectrum6_total={} C>A={:.6f} sum6={:.15f}".format(
        sum(priors["mutation_spectrum_6_counts"].values()), spec["C>A"],
        sum(spec.values())))
    print("k_avail n={} median={:.2f} iqr={:.2f}".format(
        k_avail["n"], k_avail["median"], k_avail["iqr"]))
    print("clonal pairs={} pooled={:.4f} top16_pooled={:.4f} top16_median={:.4f}".format(
        clonal["n_mutation_patient_pairs"], clonal["pooled_clonal_share"],
        clonal["top_k_by_mean_vaf"]["top_16"]["pooled_clonal_share"],
        clonal["top_k_by_mean_vaf"]["top_16"]["per_patient_median"]))
    print("chip_vaf main n={} low_vaf_share={:.6f} median={:.8g}".format(
        chip["n_obs"], chip["low_vaf_share"],
        chip["by_subset"][chip["main_subset_key"]]["median"]))
    print("chip_gene_weights n_snp={} top5=[{}] tp53={}/{}".format(
        genes["n_snp_mutations"], top5, genes["tp53_snp_mutations"],
        genes["tp53_snp_carriers"]))
    print("cfdna_input n={}/{} missing={} median={}".format(
        cfdna["n"], cfdna["n_total"], cfdna["n_missing"], cfdna["median"]))


def main():
    """Run 01.priors extraction under the wrapper environment and write priors.json."""
    project_root = require_env_dir("PROJECT_ROOT")
    run_dir = require_env_dir("RUN")
    paths_cfg, pipeline, _ = load_config(project_root)
    paths_info = resolve_project_dirs(project_root, paths_cfg)
    os.makedirs(paths_info["stage01_abs"], exist_ok=True)
    inventory = _load_inventory(project_root, paths_info)
    inputs = _resolve_inputs(project_root, paths_info, inventory)
    priors = _extract_payload(project_root, paths_info, pipeline, inputs)
    target_abs = os.path.join(paths_info["stage01_abs"], "priors.json")
    atomic_write_json(target_abs, priors, paths_info["temp_abs"])
    rel_path = relative_posix(target_abs, project_root)
    write_artifacts(run_dir, [rel_path])
    _log_summary(priors)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PriorsError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(1)
