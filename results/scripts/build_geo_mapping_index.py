#!/usr/bin/env python3
"""Build disease-to-Orphadata mapping index for frontend consumption.

Inputs:
- disease list CSV with columns: mondo_id,name
- Orphadata epidemiology XML (product9_prev)
- Orphadata cross-reference JSON (product1)
- phase1 results directory (optional, for has_final flag)

Outputs:
- disease_geo_mapping.csv
- mapping_summary.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def slugify_disease_name(name: str) -> str:
    return name.replace("/", "_").replace(" ", "_")


def normalize_name(text: str) -> str:
    s = text.lower().strip()
    s = s.replace("&", " and ").replace("/", " ").replace("-", " ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\btype\b", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def parse_mondo_numeric(mondo_id: str) -> str | None:
    value = (mondo_id or "").strip()
    match = re.search(r"MONDO[_:](\d+)", value, flags=re.IGNORECASE)
    if match:
        return match.group(1)
    if value.isdigit():
        return value
    return None


def load_prevalence_orpha_set_and_names(prevalence_xml: Path) -> tuple[set[str], dict[str, str]]:
    orpha_set: set[str] = set()
    name_to_orpha: dict[str, str] = {}
    for event, elem in ET.iterparse(prevalence_xml, events=("end",)):
        if elem.tag != "Disorder":
            continue
        orpha_code = elem.findtext("OrphaCode")
        disease_name = elem.findtext("Name")
        if orpha_code and orpha_code.strip().isdigit():
            oc = orpha_code.strip()
            orpha_set.add(oc)
            if disease_name:
                name_to_orpha[disease_name.strip()] = oc
        elem.clear()
    return orpha_set, name_to_orpha


def load_mondo_to_orpha(cross_reference_json: Path) -> dict[str, set[str]]:
    data = json.loads(cross_reference_json.read_text(encoding="utf-8"))
    mapping: dict[str, set[str]] = {}
    disorders = data["JDBOR"][0]["DisorderList"][0]["Disorder"]
    for disorder in disorders:
        orpha_code = disorder.get("OrphaCode")
        if not orpha_code:
            continue
        external_ref_list = disorder.get("ExternalReferenceList")
        if not external_ref_list:
            continue
        refs = external_ref_list[0].get("ExternalReference", [])
        for ref in refs:
            if ref.get("Source") != "MONDO":
                continue
            mondo = str(ref.get("Reference", "")).strip()
            if not mondo:
                continue
            mapping.setdefault(mondo, set()).add(str(orpha_code))
    return mapping


def load_final_result_slugs(results_dir: Path) -> set[str]:
    if not results_dir.exists():
        return set()
    return {
        path.parts[-5]
        for path in results_dir.glob("*/workspaces/task_0/output/final.json")
    }


def build_mapping(
    disease_csv: Path,
    prevalence_xml: Path,
    cross_reference_json: Path,
    results_dir: Path,
) -> tuple[list[dict[str, str]], dict]:
    disease_rows = list(csv.DictReader(disease_csv.open("r", encoding="utf-8")))
    prevalence_orpha, prevalence_name_to_orpha = load_prevalence_orpha_set_and_names(prevalence_xml)
    mondo_to_orpha = load_mondo_to_orpha(cross_reference_json)
    final_slugs = load_final_result_slugs(results_dir)

    prevalence_name_exact = {k.lower(): v for k, v in prevalence_name_to_orpha.items()}
    prevalence_name_norm = {
        normalize_name(k): v
        for k, v in prevalence_name_to_orpha.items()
        if normalize_name(k)
    }

    output_rows: list[dict[str, str]] = []
    stats = Counter()

    for row in disease_rows:
        disease_name = (row.get("name") or "").strip()
        mondo_id = (row.get("mondo_id") or "").strip()

        has_final = slugify_disease_name(disease_name) in final_slugs
        stats["total"] += 1
        if has_final:
            stats["has_final"] += 1

        mondo_norm = parse_mondo_numeric(mondo_id)
        mapped_orpha: list[str] = []
        matched_orpha_in_prevalence: list[str] = []
        mapping_method = "none"

        if mondo_norm:
            mapped_orpha = sorted(mondo_to_orpha.get(mondo_norm, set()))
            if mapped_orpha:
                mapping_method = "mondo"
                matched_orpha_in_prevalence = [oc for oc in mapped_orpha if oc in prevalence_orpha]

        if not matched_orpha_in_prevalence:
            exact_orpha = prevalence_name_exact.get(disease_name.lower())
            if exact_orpha:
                mapping_method = "name_exact"
                matched_orpha_in_prevalence = [exact_orpha]

        if not matched_orpha_in_prevalence:
            norm_orpha = prevalence_name_norm.get(normalize_name(disease_name))
            if norm_orpha:
                mapping_method = "name_norm"
                matched_orpha_in_prevalence = [norm_orpha]

        has_structured_geo = bool(matched_orpha_in_prevalence)
        if has_structured_geo:
            stats["has_structured_geo"] += 1
        else:
            stats["no_structured_geo"] += 1

        if mapping_method == "mondo":
            stats["method_mondo"] += 1
        elif mapping_method == "name_exact":
            stats["method_name_exact"] += 1
        elif mapping_method == "name_norm":
            stats["method_name_norm"] += 1
        else:
            stats["method_none"] += 1

        if has_final and has_structured_geo:
            stats["bucket_both"] += 1
        elif has_final and not has_structured_geo:
            stats["bucket_final_only"] += 1
        elif (not has_final) and has_structured_geo:
            stats["bucket_geo_only"] += 1
        else:
            stats["bucket_neither"] += 1

        output_rows.append(
            {
                "disease_name": disease_name,
                "mondo_id": mondo_id,
                "mondo_norm": mondo_norm or "",
                "has_final": str(has_final).lower(),
                "mapping_method": mapping_method,
                "mapped_orpha_codes": ";".join(mapped_orpha),
                "matched_orpha_codes_in_prevalence": ";".join(matched_orpha_in_prevalence),
                "has_structured_geo": str(has_structured_geo).lower(),
            }
        )

    summary = {
        "total_diseases": stats["total"],
        "has_final": stats["has_final"],
        "has_structured_geo": stats["has_structured_geo"],
        "mapping_method": {
            "mondo": stats["method_mondo"],
            "name_exact": stats["method_name_exact"],
            "name_norm": stats["method_name_norm"],
            "none": stats["method_none"],
        },
        "frontend_buckets": {
            "both": stats["bucket_both"],
            "final_only": stats["bucket_final_only"],
            "geo_only": stats["bucket_geo_only"],
            "neither": stats["bucket_neither"],
        },
    }
    return output_rows, summary


def write_outputs(output_rows: list[dict[str, str]], summary: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    csv_path = out_dir / "disease_geo_mapping.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(output_rows[0].keys()))
        writer.writeheader()
        writer.writerows(output_rows)

    summary_path = out_dir / "mapping_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Wrote: {csv_path}")
    print(f"Wrote: {summary_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build disease geo mapping index for frontend.")
    parser.add_argument(
        "--disease-csv",
        type=Path,
        default=Path("data/disease_list.csv"),
        help="CSV file with columns mondo_id,name",
    )
    parser.add_argument(
        "--prevalence-xml",
        type=Path,
        default=Path("data/orphadata/raw/en_product9_prev.media.xml"),
        help="Orphadata epidemiology XML",
    )
    parser.add_argument(
        "--crossref-json",
        type=Path,
        default=Path("data/orphadata/raw/en_product1_json/en_product1.json"),
        help="Orphadata cross-reference JSON",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=Path("results/phase1_batch"),
        help="Phase1 results directory used to mark has_final",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/orphadata/processed"),
        help="Output directory",
    )
    args = parser.parse_args()

    output_rows, summary = build_mapping(
        disease_csv=args.disease_csv,
        prevalence_xml=args.prevalence_xml,
        cross_reference_json=args.crossref_json,
        results_dir=args.results_dir,
    )
    write_outputs(output_rows, summary, args.out_dir)


if __name__ == "__main__":
    main()
