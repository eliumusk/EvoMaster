#!/usr/bin/env python3
"""Build dashboard dataset for phase1 disease frontend."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

MAX_EVIDENCE_ITEMS = 250
MAX_EVIDENCE_TEXT_CHARS = 2000


def slugify_disease_name(name: str) -> str:
    return name.replace("/", "_").replace(" ", "_")


def to_float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        s = str(value).strip()
        if not s:
            return None
        return float(s)
    except (TypeError, ValueError):
        return None


def parse_bool(value: str) -> bool:
    return str(value).strip().lower() == "true"


def load_txt_disease_names(disease_txt: Path) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for line in disease_txt.read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if name in seen:
            continue
        seen.add(name)
        names.append(name)
    return names


def load_disease_rows(
    disease_csv: Path,
    disease_txt: Path | None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if not disease_csv.exists():
        raise FileNotFoundError(f"Disease CSV not found: {disease_csv}")

    with disease_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        required = {"name", "mondo_id"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"Disease CSV must contain columns {sorted(required)}: {disease_csv}")
        csv_rows = [
            {
                "name": (row.get("name") or "").strip(),
                "mondo_id": (row.get("mondo_id") or "").strip(),
            }
            for row in reader
            if (row.get("name") or "").strip()
        ]

    info: dict[str, Any] = {
        "source_mode": "csv",
        "csv_count": len(csv_rows),
        "txt_count": 0,
        "missing_txt_names_in_csv": 0,
    }

    if disease_txt is None or not disease_txt.exists():
        return csv_rows, info

    txt_names = load_txt_disease_names(disease_txt)
    if not txt_names:
        return csv_rows, info

    by_name: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in csv_rows:
        by_name[row["name"]].append(row)

    selected_rows: list[dict[str, str]] = []
    missing: list[str] = []
    for name in txt_names:
        candidates = by_name.get(name, [])
        if candidates:
            selected_rows.append(
                sorted(
                    candidates,
                    key=lambda r: (r["mondo_id"] == "", r["mondo_id"]),
                )[0]
            )
        else:
            selected_rows.append({"name": name, "mondo_id": ""})
            missing.append(name)

    if missing:
        print(
            f"[warn] {len(missing)} diseases in {disease_txt} are missing from {disease_csv}; mondo_id will be empty.",
            file=sys.stderr,
        )

    info.update(
        {
            "source_mode": "txt+csv",
            "txt_count": len(txt_names),
            "missing_txt_names_in_csv": len(missing),
        }
    )
    return selected_rows, info


def load_mapping_rows(mapping_csv: Path) -> dict[tuple[str, str], dict[str, str]]:
    rows: dict[tuple[str, str], dict[str, str]] = {}
    with mapping_csv.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            key = (row["mondo_id"].strip(), row["disease_name"].strip())
            rows[key] = row
    return rows


def load_prevalence_for_orpha_codes(
    prevalence_xml: Path,
    needed_orpha_codes: set[str],
) -> dict[str, dict[str, Any]]:
    by_orpha: dict[str, dict[str, Any]] = {}
    for event, elem in ET.iterparse(prevalence_xml, events=("end",)):
        if elem.tag != "Disorder":
            continue

        orpha_code = (elem.findtext("OrphaCode") or "").strip()
        if not orpha_code or orpha_code not in needed_orpha_codes:
            elem.clear()
            continue

        disease_name = (elem.findtext("Name") or "").strip()
        entries: list[dict[str, Any]] = []

        prevalence_list = elem.find("PrevalenceList")
        if prevalence_list is not None:
            for prev in prevalence_list.findall("Prevalence"):
                def get_named_value(parent_tag: str) -> str:
                    node = prev.find(parent_tag)
                    if node is None:
                        return ""
                    name_node = node.find("Name")
                    if name_node is None or name_node.text is None:
                        return ""
                    return name_node.text.strip()

                prevalence_class = ""
                pclass_node = prev.find("PrevalenceClass")
                if pclass_node is not None:
                    pclass_name = pclass_node.find("Name")
                    if pclass_name is not None and pclass_name.text:
                        prevalence_class = pclass_name.text.strip()

                entry = {
                    "source": (prev.findtext("Source") or "").strip(),
                    "prevalence_type": get_named_value("PrevalenceType"),
                    "qualification": get_named_value("PrevalenceQualification"),
                    "prevalence_class": prevalence_class,
                    "val_moy": to_float_or_none(prev.findtext("ValMoy")),
                    "geography": get_named_value("PrevalenceGeographic"),
                    "validation_status": get_named_value("PrevalenceValidationStatus"),
                }
                entries.append(entry)

        by_orpha[orpha_code] = {
            "orpha_code": orpha_code,
            "orpha_name": disease_name,
            "entries": entries,
        }
        elem.clear()

    return by_orpha


def normalize_identifiers(raw: Any) -> dict[str, Any]:
    ids = raw if isinstance(raw, dict) else {}
    synonyms = ids.get("synonyms")
    if not isinstance(synonyms, list):
        synonyms = []
    return {
        "mondo": ids.get("mondo"),
        "orphanet": ids.get("orphanet"),
        "synonyms": synonyms,
    }


def normalize_molecular_profile(raw: Any) -> dict[str, Any]:
    mp = raw if isinstance(raw, dict) else {}
    return {
        "gene_symbol": mp.get("gene_symbol"),
        "genomic_locus": mp.get("genomic_locus"),
        "transcript": mp.get("transcript"),
        "mutation_info": mp.get("mutation_info"),
        "flanking_sequence": mp.get("flanking_sequence"),
    }


def normalize_sequences(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "wild_type_sequence": obj.get("Wild-Type Sequence") or obj.get("wild_type_sequence"),
        "mutant_sequence": obj.get("Mutant Sequence") or obj.get("mutant_sequence"),
        "intended_edited_sequence": obj.get("Intended Edited Sequence") or obj.get("intended_edited_sequence"),
    }


def normalize_clinical_landscape(raw: Any) -> dict[str, Any]:
    cl = raw if isinstance(raw, dict) else {}
    return {
        "epidemiology": cl.get("epidemiology"),
        "standard_of_care": cl.get("standard_of_care"),
        "pipeline_progress": cl.get("pipeline_progress"),
    }


def normalize_score_dimension(raw: Any) -> dict[str, Any]:
    item = raw if isinstance(raw, dict) else {}
    evidence_ids = item.get("evidence_ids")
    if not isinstance(evidence_ids, list):
        evidence_ids = []
    return {
        "score": item.get("score"),
        "rationale": item.get("rationale"),
        "evidence_ids": evidence_ids,
        "breakdown": item.get("breakdown"),
        "calc": item.get("calc"),
        "confidence": item.get("confidence"),
    }


def normalize_scores(raw: Any) -> dict[str, Any]:
    scores = raw if isinstance(raw, dict) else {}
    return {
        "urgency": normalize_score_dimension(scores.get("urgency")),
        "severity": normalize_score_dimension(scores.get("severity")),
        "feasibility": normalize_score_dimension(scores.get("feasibility")),
        "overall": normalize_score_dimension(scores.get("overall")),
    }


def truncate_text(value: Any, max_chars: int) -> str:
    text = str(value or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def normalize_evidence_item(item: dict[str, Any], max_text_chars: int) -> dict[str, Any]:
    supports = item.get("supports")
    if not isinstance(supports, dict):
        supports = {}
    facts = supports.get("facts")
    score_dims = supports.get("scores")
    if not isinstance(facts, list):
        facts = []
    if not isinstance(score_dims, list):
        score_dims = []

    return {
        "evidence_id": item.get("evidence_id"),
        "source_type": item.get("source_type"),
        "source": item.get("source"),
        "title": item.get("title"),
        "url_or_id": item.get("url_or_id"),
        "date": item.get("date"),
        "confidence": item.get("confidence"),
        "text": truncate_text(item.get("content") or item.get("snippet"), max_text_chars),
        "supports": {
            "facts": facts,
            "scores": score_dims,
        },
    }


def normalize_evidence_index(
    raw: Any,
    required_ids: set[str],
    max_items: int = MAX_EVIDENCE_ITEMS,
    max_text_chars: int = MAX_EVIDENCE_TEXT_CHARS,
) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    kept_ids: set[str] = set()
    needed = set(required_ids)

    for item in raw:
        if not isinstance(item, dict):
            continue
        normalized = normalize_evidence_item(item, max_text_chars=max_text_chars)
        evidence_id = (normalized.get("evidence_id") or "").strip()
        if evidence_id and evidence_id in kept_ids:
            continue
        if len(result) >= max_items and (not evidence_id or evidence_id not in needed):
            continue
        result.append(normalized)
        if evidence_id:
            kept_ids.add(evidence_id)
            needed.discard(evidence_id)
        if len(result) >= max_items and not needed:
            break
    return result


def normalize_data_quality(raw: Any) -> dict[str, Any]:
    dq = raw if isinstance(raw, dict) else {}
    coverage = dq.get("coverage") if isinstance(dq.get("coverage"), dict) else {}
    facts = coverage.get("facts")
    score_dims = coverage.get("scores")
    if not isinstance(facts, list):
        facts = []
    if not isinstance(score_dims, list):
        score_dims = []
    gaps = dq.get("gaps")
    if not isinstance(gaps, list):
        gaps = []
    return {
        "coverage": {
            "facts": facts,
            "scores": score_dims,
        },
        "gaps": gaps,
    }


def normalize_final_result(raw: dict[str, Any]) -> dict[str, Any]:
    scores = normalize_scores(raw.get("scores"))
    required_ids: set[str] = set()
    for dim in ("urgency", "severity", "feasibility", "overall"):
        evidence_ids = scores.get(dim, {}).get("evidence_ids")
        if isinstance(evidence_ids, list):
            required_ids.update([str(x) for x in evidence_ids if str(x).strip()])

    return {
        "disease": raw.get("disease"),
        "identifiers": normalize_identifiers(raw.get("identifiers")),
        "molecular_profile": normalize_molecular_profile(raw.get("molecular_profile")),
        "sequences": normalize_sequences(raw),
        "therapeutic_goal": raw.get("therapeutic_goal"),
        "clinical_landscape": normalize_clinical_landscape(raw.get("clinical_landscape")),
        "scores": scores,
        "data_quality": normalize_data_quality(raw.get("data_quality")),
        "evidence_index": normalize_evidence_index(
            raw.get("evidence_index"),
            required_ids=required_ids,
        ),
    }


def load_final_results_by_slug(results_dir: Path) -> dict[str, dict[str, Any]]:
    by_slug: dict[str, dict[str, Any]] = {}
    if not results_dir.exists():
        return by_slug

    for path in results_dir.glob("*/workspaces/task_0/output/final.json"):
        slug = path.parts[-5]
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(raw, dict):
            continue
        by_slug[slug] = normalize_final_result(raw)
    return by_slug


def is_non_country_geo(name: str) -> bool:
    n = " ".join(name.strip().lower().split())
    if not n:
        return True

    # Keep strict phrase matching to avoid misclassifying countries like "South Africa".
    region_like_exact = {
        "worldwide",
        "world",
        "international",
        "europe",
        "asia",
        "africa",
        "north america",
        "south america",
        "latin america",
        "middle east",
        "oceania",
        "south east asia",
    }
    if n in region_like_exact:
        return True

    region_like_prefixes = (
        "worldwide ",
        "international ",
    )
    return n.startswith(region_like_prefixes)


def build_geo_summary(entries: list[dict[str, Any]]) -> dict[str, Any]:
    geo_counter = Counter()
    country_counter = Counter()
    region_counter = Counter()

    for item in entries:
        geo = (item.get("geography") or "").strip()
        if not geo:
            continue
        geo_counter[geo] += 1
        if is_non_country_geo(geo):
            region_counter[geo] += 1
        else:
            country_counter[geo] += 1

    return {
        "entry_count": len(entries),
        "unique_geography_count": len(geo_counter),
        "country_distribution": dict(country_counter),
        "region_distribution": dict(region_counter),
        "top_geographies": [{"name": k, "count": v} for k, v in geo_counter.most_common(12)],
    }


def build_dataset(
    disease_csv: Path,
    disease_txt: Path | None,
    mapping_csv: Path,
    prevalence_xml: Path,
    results_dir: Path,
) -> dict[str, Any]:
    mapping_rows = load_mapping_rows(mapping_csv)
    disease_rows, disease_input_info = load_disease_rows(
        disease_csv=disease_csv,
        disease_txt=disease_txt,
    )
    final_by_slug = load_final_results_by_slug(results_dir)

    needed_orpha_codes: set[str] = set()
    for row in mapping_rows.values():
        codes = (row.get("matched_orpha_codes_in_prevalence") or "").strip()
        if not codes:
            continue
        needed_orpha_codes.update([x for x in codes.split(";") if x])

    prevalence_by_orpha = load_prevalence_for_orpha_codes(prevalence_xml, needed_orpha_codes)

    items: list[dict[str, Any]] = []
    bucket_counter = Counter()
    mapping_method_counter = Counter()

    for row in disease_rows:
        disease_name = row["name"].strip()
        mondo_id = row["mondo_id"].strip()
        key = (mondo_id, disease_name)
        mapping = mapping_rows.get(key, {})

        slug = slugify_disease_name(disease_name)
        final_data = final_by_slug.get(slug)
        has_final = parse_bool(mapping.get("has_final", "false")) or (final_data is not None)

        matched_codes_raw = (mapping.get("matched_orpha_codes_in_prevalence") or "").strip()
        matched_orpha_codes = [x for x in matched_codes_raw.split(";") if x]

        geo_entries: list[dict[str, Any]] = []
        for code in matched_orpha_codes:
            orpha_data = prevalence_by_orpha.get(code)
            if not orpha_data:
                continue
            for entry in orpha_data["entries"]:
                geo_entries.append(
                    {
                        "orpha_code": code,
                        "orpha_name": orpha_data["orpha_name"],
                        **entry,
                    }
                )

        has_geo = bool(geo_entries)
        if has_final and has_geo:
            bucket = "both"
        elif has_final and not has_geo:
            bucket = "final_only"
        elif (not has_final) and has_geo:
            bucket = "geo_only"
        else:
            bucket = "neither"

        mapping_method = mapping.get("mapping_method", "none")
        bucket_counter[bucket] += 1
        mapping_method_counter[mapping_method] += 1

        items.append(
            {
                "slug": slug,
                "disease_name": disease_name,
                "mondo_id": mondo_id,
                "has_final": has_final,
                "has_structured_geo": has_geo,
                "bucket": bucket,
                "mapping_method": mapping_method,
                "matched_orpha_codes": matched_orpha_codes,
                "geo": {
                    "summary": build_geo_summary(geo_entries),
                    "entries": geo_entries,
                },
                "final": final_data,
            }
        )

    dataset = {
        "meta": {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "total_diseases": len(items),
            "bucket_counts": dict(bucket_counter),
            "mapping_method_counts": dict(mapping_method_counter),
            "total_final_results_loaded": len(final_by_slug),
            "disease_input": disease_input_info,
            "evidence_limits": {
                "max_items_per_disease": MAX_EVIDENCE_ITEMS,
                "max_text_chars_per_item": MAX_EVIDENCE_TEXT_CHARS,
            },
        },
        "diseases": items,
    }
    return dataset


def split_for_frontend(dataset: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    index_items: list[dict[str, Any]] = []
    detail_items: list[dict[str, Any]] = []
    slug_counter: Counter[str] = Counter()

    for item in dataset.get("diseases", []):
        slug = (item.get("slug") or "").strip() or "disease"
        slug_counter[slug] += 1
        disease_id = slug if slug_counter[slug] == 1 else f"{slug}__{slug_counter[slug]}"

        final_data = item.get("final") if isinstance(item.get("final"), dict) else None
        overall_score = None
        if final_data:
            overall_score = (
                final_data.get("scores", {})
                .get("overall", {})
                .get("score")
            )

        geo_obj = item.get("geo") if isinstance(item.get("geo"), dict) else {}
        geo_summary = geo_obj.get("summary") if isinstance(geo_obj.get("summary"), dict) else {}

        index_items.append(
            {
                "id": disease_id,
                "slug": item.get("slug"),
                "disease_name": item.get("disease_name"),
                "mondo_id": item.get("mondo_id"),
                "has_final": bool(item.get("has_final")),
                "has_structured_geo": bool(item.get("has_structured_geo")),
                "bucket": item.get("bucket"),
                "mapping_method": item.get("mapping_method"),
                "matched_orpha_codes": item.get("matched_orpha_codes") or [],
                "geo_summary": geo_summary,
                "overall_score": overall_score,
                "details_file": f"{disease_id}.json",
            }
        )

        detail_items.append(
            {
                "id": disease_id,
                "slug": item.get("slug"),
                "disease_name": item.get("disease_name"),
                "mondo_id": item.get("mondo_id"),
                "has_final": bool(item.get("has_final")),
                "has_structured_geo": bool(item.get("has_structured_geo")),
                "bucket": item.get("bucket"),
                "mapping_method": item.get("mapping_method"),
                "matched_orpha_codes": item.get("matched_orpha_codes") or [],
                "geo": geo_obj,
                "final": final_data,
            }
        )

    index_data = {
        "meta": {
            **dataset.get("meta", {}),
            "format": "split_v1",
            "details_count": len(detail_items),
        },
        "diseases": index_items,
    }
    return index_data, detail_items


def write_split_dashboard_data(
    dataset: dict[str, Any],
    out_dir: Path,
    index_file: str,
    details_dir_name: str,
) -> tuple[Path, Path]:
    index_data, detail_items = split_for_frontend(dataset)

    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / index_file
    index_path.write_text(
        json.dumps(index_data, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    details_dir = out_dir / details_dir_name
    if details_dir.exists():
        shutil.rmtree(details_dir)
    details_dir.mkdir(parents=True, exist_ok=True)

    for item in detail_items:
        file_name = item["id"] + ".json"
        (details_dir / file_name).write_text(
            json.dumps(item, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    return index_path, details_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Build phase1 frontend dashboard JSON dataset.")
    parser.add_argument("--disease-csv", type=Path, default=Path("data/disease_list.csv"))
    parser.add_argument(
        "--disease-txt",
        type=Path,
        default=Path("data/disease_list.txt"),
        help="Optional disease text list (one disease name per line) to control disease set/order.",
    )
    parser.add_argument("--mapping-csv", type=Path, default=Path("data/orphadata/processed/disease_geo_mapping.csv"))
    parser.add_argument("--prevalence-xml", type=Path, default=Path("data/orphadata/raw/en_product9_prev.media.xml"))
    parser.add_argument("--results-dir", type=Path, default=Path("results/phase1_batch"))
    parser.add_argument("--out-dir", type=Path, default=Path("results/phase1_frontend/data"))
    parser.add_argument("--out-file", type=str, default="dashboard_data.json")
    parser.add_argument("--index-file", type=str, default="dashboard_index.json")
    parser.add_argument("--details-dir-name", type=str, default="details")
    parser.add_argument(
        "--write-monolith",
        action="store_true",
        help="Also write monolithic dashboard_data.json (large, slower for frontend load).",
    )
    parser.add_argument(
        "--frontend-template",
        type=Path,
        default=Path("results/phase1_frontend/index.html"),
        help="Optional frontend index.html template to publish next to --out-dir.",
    )
    args = parser.parse_args()

    dataset = build_dataset(
        disease_csv=args.disease_csv,
        disease_txt=args.disease_txt,
        mapping_csv=args.mapping_csv,
        prevalence_xml=args.prevalence_xml,
        results_dir=args.results_dir,
    )

    index_path, details_dir = write_split_dashboard_data(
        dataset=dataset,
        out_dir=args.out_dir,
        index_file=args.index_file,
        details_dir_name=args.details_dir_name,
    )
    print(f"Wrote: {index_path}")
    print(f"Wrote detail files: {details_dir}")

    if args.write_monolith:
        out_path = args.out_dir / args.out_file
        out_path.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
        print(f"Wrote monolith: {out_path}")
    else:
        stale_path = args.out_dir / args.out_file
        if stale_path.exists():
            stale_path.unlink()
            print(f"Removed stale monolith: {stale_path}")

    if args.frontend_template.exists():
        publish_index = args.out_dir.parent / "index.html"
        if args.frontend_template.resolve() == publish_index.resolve():
            print(f"Frontend template already in place: {publish_index}")
        else:
            shutil.copy2(args.frontend_template, publish_index)
            print(f"Published frontend: {publish_index}")
    else:
        print(f"[warn] Frontend template not found, skipped: {args.frontend_template}", file=sys.stderr)

    print(json.dumps(dataset["meta"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
